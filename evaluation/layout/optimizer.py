"""Five-term optimization of the structural graph shared by A and B."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import acos, exp, isfinite, sqrt
from typing import Mapping

from evaluation.layout.graph_to_optimize import GraphToOptimize


@dataclass(frozen=True)
class LayoutOptimizationSettings:
    iterations: int = 200
    learning_rate: float = 0.001
    weight_stress: float = 0.35
    weight_ideal_edge_length: float = 5000.0
    weight_angular: float = 1750.0
    weight_crossing: float = 0.18
    weight_overlap: float = 5.0
    boundary_learning_rate: float = 0.01
    angular_delta: float = 1e-4

    def __post_init__(self) -> None:
        if type(self.iterations) is not int or self.iterations < 0:
            raise ValueError("iterations must be a nonnegative integer")
        if any(not isfinite(value) or value <= 0 for value in (
            self.learning_rate, self.weight_stress, self.weight_ideal_edge_length,
            self.weight_angular, self.weight_crossing, self.weight_overlap,
            self.boundary_learning_rate, self.angular_delta,
        )):
            raise ValueError("optimization parameters must be finite and positive")


def _distance(left: list[float], right: list[float]) -> float:
    # Use the same epsilon as OptimizeLayoutService.distance.
    return sqrt((left[0] - right[0]) ** 2 + (left[1] - right[1]) ** 2 + 1e-9)


def _angle(center: list[float], left: list[float], right: list[float]) -> float:
    ux, uy = left[0] - center[0], left[1] - center[1]
    vx, vy = right[0] - center[0], right[1] - center[1]
    cosine = (ux * vx + uy * vy) / (sqrt(ux * ux + uy * uy + 1e-9) * sqrt(vx * vx + vy * vy + 1e-9))
    return acos(max(-1.0, min(1.0, cosine)))


def _crossing_endpoints(pair: tuple[tuple[str, str], tuple[str, str]]) -> tuple[tuple[str, float], ...]:
    return ((pair[0][0], 1.0), (pair[0][1], 1.0), (pair[1][0], -1.0), (pair[1][1], -1.0))


def optimize_layout(
    graph: GraphToOptimize,
    initial_coordinates: Mapping[str, tuple[float, float]],
    *,
    settings: LayoutOptimizationSettings = LayoutOptimizationSettings(),
) -> dict[str, tuple[float, float]]:
    """Apply the Kotlin OptimizeLayoutService updates without the transition term and return the final iteration."""

    node_ids = [community.community_id for community in graph.communities]
    if set(initial_coordinates) != set(node_ids):
        raise ValueError("initial coordinates must cover every optimization community")
    positions = {node_id: list(initial_coordinates[node_id]) for node_id in node_ids}
    if any(not all(isfinite(value) for value in position) for position in positions.values()):
        raise ValueError("initial coordinates must be finite")
    edges = [(edge.source_community_id, edge.target_community_id) for edge in graph.structural_edges]
    edge_set = {tuple(sorted(edge)) for edge in edges}
    adjacency: dict[str, list[str]] = {}
    for source, target in edges:
        adjacency.setdefault(source, []).append(target)
        adjacency.setdefault(target, []).append(source)
    shortest_paths: dict[tuple[str, str], int] = {}
    for source in adjacency:
        distances = {source: 0}
        queue = [source]
        for current in queue:
            for neighbor in adjacency[current]:
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)
        shortest_paths.update({(source, target): distance for target, distance in distances.items() if target != source})
    triplets = [
        (left, center, right)
        for center, neighbors in adjacency.items()
        for left, right in combinations(neighbors, 2)
    ]
    crossing_pairs = [
        (left, right) for left, right in combinations(edges, 2)
        if len(set((*left, *right))) == 4
    ]
    boundaries: dict[tuple[tuple[str, str], tuple[str, str]], list[float]] = {}
    for pair in crossing_pairs:
        left_mid = [(positions[pair[0][0]][axis] + positions[pair[0][1]][axis]) / 2 for axis in (0, 1)]
        right_mid = [(positions[pair[1][0]][axis] + positions[pair[1][1]][axis]) / 2 for axis in (0, 1)]
        wx, wy = left_mid[0] - right_mid[0], left_mid[1] - right_mid[1]
        boundaries[pair] = [wx, wy, -(wx * (left_mid[0] + right_mid[0]) / 2 + wy * (left_mid[1] + right_mid[1]) / 2)]
    radii = {community.community_id: 1.0 + 0.3 * sqrt(community.layout_weight) for community in graph.communities}

    for _ in range(settings.iterations):
        gradients = {node_id: [0.0, 0.0] for node_id in node_ids}
        ideal_length = sum(_distance(positions[source], positions[target]) for source, target in edges) / len(edges) if edges else 0.0
        for left, right in combinations(node_ids, 2):
            distance = _distance(positions[left], positions[right])
            ux = (positions[left][0] - positions[right][0]) / distance
            uy = (positions[left][1] - positions[right][1]) / distance
            ideal = shortest_paths.get((left, right))
            if ideal is not None:
                stress = settings.weight_stress / len(shortest_paths) / (ideal * ideal) * 2 * (distance - ideal)
                gradients[left][0] += stress * ux
                gradients[left][1] += stress * uy
                gradients[right][0] -= stress * ux
                gradients[right][1] -= stress * uy
            if tuple(sorted((left, right))) in edge_set and ideal_length > 0:
                edge_gradient = settings.weight_ideal_edge_length / len(edges) * 2 * (distance - ideal_length) / (ideal_length * ideal_length)
                gradients[left][0] += edge_gradient * ux
                gradients[left][1] += edge_gradient * uy
                gradients[right][0] -= edge_gradient * ux
                gradients[right][1] -= edge_gradient * uy
            minimum_distance = radii[left] + radii[right]
            if distance < minimum_distance:
                overlap = settings.weight_overlap / (len(node_ids) ** 2) * -2 * (minimum_distance - distance)
                gradients[left][0] += overlap * ux
                gradients[left][1] += overlap * uy
                gradients[right][0] -= overlap * ux
                gradients[right][1] -= overlap * uy

        for left, center, right in triplets:
            for node_id in (left, center, right):
                point = positions[node_id]
                for axis in (0, 1):
                    point[axis] += settings.angular_delta
                    positive = exp(-_angle(positions[center], positions[left], positions[right]))
                    point[axis] -= 2 * settings.angular_delta
                    negative = exp(-_angle(positions[center], positions[left], positions[right]))
                    point[axis] += settings.angular_delta
                    gradients[node_id][axis] += settings.weight_angular / len(triplets) * (positive - negative) / (2 * settings.angular_delta)

        for pair in crossing_pairs:
            boundary = boundaries[pair]
            grad_wx, grad_wy, grad_b = 2 * boundary[0], 2 * boundary[1], 0.0
            for node_id, label in _crossing_endpoints(pair):
                point = positions[node_id]
                margin = 1 - label * (point[0] * boundary[0] + point[1] * boundary[1] + boundary[2])
                if margin > 0:
                    grad_wx -= label * point[0]
                    grad_wy -= label * point[1]
                    grad_b -= label
            boundary[0] -= settings.boundary_learning_rate * grad_wx
            boundary[1] -= settings.boundary_learning_rate * grad_wy
            boundary[2] -= settings.boundary_learning_rate * grad_b
        for pair in crossing_pairs:
            wx, wy, b = boundaries[pair]
            for node_id, label in _crossing_endpoints(pair):
                point = positions[node_id]
                if 1 - label * (point[0] * wx + point[1] * wy + b) > 0:
                    gradients[node_id][0] -= settings.weight_crossing / len(crossing_pairs) * label * wx
                    gradients[node_id][1] -= settings.weight_crossing / len(crossing_pairs) * label * wy

        for node_id in node_ids:
            positions[node_id][0] -= settings.learning_rate * gradients[node_id][0]
            positions[node_id][1] -= settings.learning_rate * gradients[node_id][1]
        if any(not all(isfinite(value) for value in point) for point in positions.values()):
            raise ArithmeticError("structural optimization produced nonfinite coordinates")
    return {node_id: (point[0], point[1]) for node_id, point in positions.items()}
