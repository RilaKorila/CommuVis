"""Rerun six-term Global Layout optimization in the evaluation code to verify the saved condition C output."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import acos, exp, isfinite, sqrt
from typing import Mapping

from evaluation.conditions.shared_window.community_graph import SharedWindowCommunityGraph
from evaluation.layout.optimizer import LayoutOptimizationSettings


@dataclass(frozen=True)
class TransitionReplay:
    final_coordinates: Mapping[str, tuple[float, float]]
    metrics: tuple[Mapping[str, float | int], ...]


class ReplayDivergenceError(ArithmeticError):
    """Record the first non-finite iteration and the last finite diagnostics before it."""

    def __init__(self, iteration: int, last_finite_metrics: Mapping[str, float | int], reason: str) -> None:
        self.iteration = iteration
        self.last_finite_metrics = dict(last_finite_metrics)
        super().__init__(f"iteration {iteration}: {reason}")


def _distance(left: list[float], right: list[float]) -> float:
    return sqrt((left[0] - right[0]) ** 2 + (left[1] - right[1]) ** 2 + 1e-9)


def _angle(center: list[float], left: list[float], right: list[float]) -> float:
    ux, uy = left[0] - center[0], left[1] - center[1]
    vx, vy = right[0] - center[0], right[1] - center[1]
    cosine = (ux * vx + uy * vy) / (sqrt(ux * ux + uy * uy + 1e-9) * sqrt(vx * vx + vy * vy + 1e-9))
    return acos(max(-1.0, min(1.0, cosine)))


def _endpoints(pair: tuple[tuple[str, str], tuple[str, str]]) -> tuple[tuple[str, float], ...]:
    return ((pair[0][0], 1.0), (pair[0][1], 1.0), (pair[1][0], -1.0), (pair[1][1], -1.0))


def replay_transition_optimization(
    graph: SharedWindowCommunityGraph,
    *,
    transition_coefficient: float = 1.0,
    settings: LayoutOptimizationSettings = LayoutOptimizationSettings(),
) -> TransitionReplay:
    """Rerun through the final iteration with coefficient 1 to verify C or coefficient 0 to diagnose B."""

    if settings != LayoutOptimizationSettings():
        raise ValueError("normal C replay must use the fixed 200-iteration settings")
    if transition_coefficient not in (0.0, 1.0):
        raise ValueError("transition coefficient must be zero or one")
    node_ids = [community.dynamic_community_id for community in graph.communities]
    if set(node_ids) != set(graph.initial_coordinates):
        raise ValueError("initial Global Layout must cover the Bone")
    positions = {node_id: list(graph.initial_coordinates[node_id]) for node_id in node_ids}
    if any(not all(isfinite(value) for value in point) for point in positions.values()):
        raise ValueError("initial coordinates must be finite")
    edges = [(edge.source, edge.target) for edge in graph.structural_edges]
    edge_set = {tuple(sorted(edge)) for edge in edges}
    adjacency: dict[str, list[str]] = {}
    for source, target in edges:
        for node_id, neighbor in ((source, target), (target, source)):
            neighbors = adjacency.setdefault(node_id, [])
            if neighbor not in neighbors:
                neighbors.append(neighbor)
    shortest_paths: dict[tuple[str, str], int] = {}
    for source in adjacency:
        distances = {source: 0}
        queue = [source]
        for current in queue:
            for neighbor in adjacency[current]:
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)
        shortest_paths.update({(source, target): hops for target, hops in distances.items() if target != source})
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
    radii = {community.dynamic_community_id: 1.0 + 0.3 * sqrt(community.layout_weight) for community in graph.communities}
    transitions = {tuple(sorted((edge.source, edge.target))): float(edge.weight) for edge in graph.transition_edges}

    def measure(iteration: int, ideal_length: float) -> dict[str, float | int]:
        stress = sum(
            (_distance(positions[source], positions[target]) - hops) ** 2 / (hops * hops)
            for (source, target), hops in shortest_paths.items()
        ) / len(shortest_paths) if shortest_paths else 0.0
        edge_deviation = sum(
            ((_distance(positions[source], positions[target]) - ideal_length) / ideal_length) ** 2
            for source, target in edges
        ) / len(edges) if edges and ideal_length > 0 else 0.0
        angular = sum(exp(-_angle(positions[center], positions[left], positions[right])) for left, center, right in triplets) / len(triplets) if triplets else 0.0
        crossing = sum(
            boundary[0] ** 2 + boundary[1] ** 2 + sum(
                max(0.0, 1 - label * (positions[node_id][0] * boundary[0] + positions[node_id][1] * boundary[1] + boundary[2]))
                for node_id, label in _endpoints(pair)
            )
            for pair, boundary in boundaries.items()
        ) / len(crossing_pairs) if crossing_pairs else 0.0
        overlap = sum(
            max(0.0, radii[left] + radii[right] - _distance(positions[left], positions[right])) ** 2
            for left, right in combinations(node_ids, 2)
        ) / (len(node_ids) ** 2) if node_ids else 0.0
        displacement = sum(
            weight * _distance(positions[left], positions[right])
            for (left, right), weight in transitions.items()
        ) / len(transitions) if transitions else 0.0
        total = (
            settings.weight_stress * stress
            + settings.weight_ideal_edge_length * edge_deviation
            + settings.weight_angular * angular
            + settings.weight_crossing * crossing
            + transition_coefficient * displacement
            + settings.weight_overlap * overlap
        )
        return {
            "iteration": iteration,
            "stress": stress,
            "crossing_loss": crossing,
            "overlap_penalty": overlap,
            "angular_loss": angular,
            "edge_length_deviation": edge_deviation,
            "transition_displacement": displacement,
            "total_loss": total,
        }

    initial_mean_length = sum(_distance(positions[source], positions[target]) for source, target in edges) / len(edges) if edges else 0.0
    initial_metrics = measure(0, initial_mean_length)
    if any(not isfinite(value) for value in initial_metrics.values()):
        raise ReplayDivergenceError(0, {}, "nonfinite initial metrics")
    metrics = [initial_metrics]
    for iteration in range(1, settings.iterations + 1):
        gradients = {node_id: [0.0, 0.0] for node_id in node_ids}
        ideal_length = sum(_distance(positions[source], positions[target]) for source, target in edges) / len(edges) if edges else 0.0
        for left, right in combinations(node_ids, 2):
            distance = _distance(positions[left], positions[right])
            ux = (positions[left][0] - positions[right][0]) / distance
            uy = (positions[left][1] - positions[right][1]) / distance
            ideal = shortest_paths.get((left, right))
            if ideal is not None:
                gradient = settings.weight_stress / len(shortest_paths) / (ideal * ideal) * 2 * (distance - ideal)
                gradients[left][0] += gradient * ux
                gradients[left][1] += gradient * uy
                gradients[right][0] -= gradient * ux
                gradients[right][1] -= gradient * uy
            if tuple(sorted((left, right))) in edge_set and ideal_length > 0:
                gradient = settings.weight_ideal_edge_length / len(edges) * 2 * (distance - ideal_length) / (ideal_length * ideal_length)
                gradients[left][0] += gradient * ux
                gradients[left][1] += gradient * uy
                gradients[right][0] -= gradient * ux
                gradients[right][1] -= gradient * uy
            transition_weight = transitions.get(tuple(sorted((left, right))), 0.0)
            if transition_weight > 0 and distance > radii[left] + radii[right] + 0.5:
                gradient = transition_coefficient * transition_weight / len(transitions)
                gradients[left][0] += gradient * ux
                gradients[left][1] += gradient * uy
                gradients[right][0] -= gradient * ux
                gradients[right][1] -= gradient * uy
            minimum_distance = radii[left] + radii[right]
            if distance < minimum_distance:
                gradient = settings.weight_overlap / (len(node_ids) ** 2) * -2 * (minimum_distance - distance)
                gradients[left][0] += gradient * ux
                gradients[left][1] += gradient * uy
                gradients[right][0] -= gradient * ux
                gradients[right][1] -= gradient * uy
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
            for node_id, label in _endpoints(pair):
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
            wx, wy, boundary_b = boundaries[pair]
            for node_id, label in _endpoints(pair):
                point = positions[node_id]
                if 1 - label * (point[0] * wx + point[1] * wy + boundary_b) > 0:
                    gradients[node_id][0] -= settings.weight_crossing / len(crossing_pairs) * label * wx
                    gradients[node_id][1] -= settings.weight_crossing / len(crossing_pairs) * label * wy
        for node_id in node_ids:
            positions[node_id][0] -= settings.learning_rate * gradients[node_id][0]
            positions[node_id][1] -= settings.learning_rate * gradients[node_id][1]
        if any(not all(isfinite(value) for value in point) for point in positions.values()):
            raise ReplayDivergenceError(iteration, metrics[-1], "nonfinite coordinates")
        measured = measure(iteration, ideal_length)
        if any(not isfinite(value) for value in measured.values()):
            raise ReplayDivergenceError(iteration, metrics[-1], "nonfinite metrics")
        metrics.append(measured)
    return TransitionReplay(
        {node_id: (point[0], point[1]) for node_id, point in positions.items()},
        tuple(metrics),
    )
