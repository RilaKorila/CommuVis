"""Measure readability of the final Graph View layout for each snapshot."""

from __future__ import annotations

from collections import deque
from itertools import combinations
from math import acos, degrees, hypot, isfinite
from statistics import median
from typing import Any, Mapping

from evaluation.common.display_coordinates import DisplayCoordinateTransform


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    return ordered[lower] * (1 - (index - lower)) + ordered[min(lower + 1, len(ordered) - 1)] * (index - lower)


def _rate(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "count": numerator, "denominator": denominator,
        "value": numerator / denominator if denominator else None,
        "missing_reason": None if denominator else "no_eligible_pairs",
    }


def _crossing_kind(a: tuple[float, float], b: tuple[float, float],
                   c: tuple[float, float], d: tuple[float, float]) -> str:
    def cross(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    scale = max(hypot(b[0] - a[0], b[1] - a[1]) * hypot(d[0] - c[0], d[1] - c[1]), 1.0)
    tolerance = 1e-12 * scale
    orientations = (cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b))
    if all(abs(value) <= tolerance for value in orientations):
        direction = 0 if abs(b[0] - a[0]) >= abs(b[1] - a[1]) else 1
        overlap = min(max(a[direction], b[direction]), max(c[direction], d[direction])) - max(
            min(a[direction], b[direction]), min(c[direction], d[direction]))
        return "collinear_overlap" if overlap > 1e-9 else "touch" if overlap >= -1e-9 else "none"
    first, second, third, fourth = orientations
    if first * second < -tolerance * tolerance and third * fourth < -tolerance * tolerance:
        return "proper"
    if (first <= tolerance and second >= -tolerance or second <= tolerance and first >= -tolerance) and (
        third <= tolerance and fourth >= -tolerance or fourth <= tolerance and third >= -tolerance
    ):
        return "touch"
    return "none"


def measure_graph_readability(
    nodes: list[Mapping[str, Any]], edges: list[Mapping[str, Any]],
    transform: DisplayCoordinateTransform, *, marker_diameter_px: float = 6.0,
    declared_community_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Compute common metrics from rendered nodes and edges independently of the objective."""

    if not isfinite(marker_diameter_px) or marker_diameter_px <= 0:
        raise ValueError("marker diameter must be finite and positive")
    points: dict[str, tuple[float, float]] = {}
    community_nodes: dict[str, list[str]] = {}
    for node in nodes:
        node_id = node["id"]
        community_id = node.get("community_id", node.get("communityId"))
        if not isinstance(node_id, str) or not node_id or node_id in points:
            raise ValueError("node IDs must be unique nonempty strings")
        if not isinstance(community_id, str) or not community_id:
            raise ValueError("every displayed node needs a community ID")
        points[node_id] = transform.to_pixel(node["x"], node["y"])
        community_nodes.setdefault(community_id, []).append(node_id)
    if declared_community_ids is not None and not set(community_nodes).issubset(declared_community_ids):
        raise ValueError("displayed node belongs to an undeclared community")
    displayed_edges: list[tuple[str, str]] = []
    excluded_missing_endpoint = 0
    excluded_self_loop = 0
    for edge in edges:
        source, target = edge["source"], edge["target"]
        if source not in points or target not in points:
            excluded_missing_endpoint += 1
        elif source == target:
            # Segments with coincident node centers are invisible in Graph View and excluded from the displayed edge count.
            excluded_self_loop += 1
        else:
            displayed_edges.append((source, target))
    diagonal = hypot(transform.viewport.width, transform.viewport.height)
    crossing_counts = {"proper": 0, "touch": 0, "collinear_overlap": 0}
    eligible_crossing_pairs = 0
    excluded_shared_endpoint_pairs = 0
    excluded_zero_length_pairs = 0
    for (source_a, target_a), (source_b, target_b) in combinations(displayed_edges, 2):
        if len({source_a, target_a, source_b, target_b}) < 4:
            excluded_shared_endpoint_pairs += 1
            continue
        eligible_crossing_pairs += 1
        if points[source_a] == points[target_a] or points[source_b] == points[target_b]:
            excluded_zero_length_pairs += 1
            continue
        kind = _crossing_kind(points[source_a], points[target_a], points[source_b], points[target_b])
        if kind in crossing_counts:
            crossing_counts[kind] += 1

    overlap_count = sum(
        hypot(points[left][0] - points[right][0], points[left][1] - points[right][1]) < marker_diameter_px
        for left, right in combinations(points, 2)
    )
    envelopes = {}
    for community_id, members in community_nodes.items():
        center = (sum(points[node_id][0] for node_id in members) / len(members),
                  sum(points[node_id][1] for node_id in members) / len(members))
        radius = max(14.0, max(hypot(points[node_id][0] - center[0], points[node_id][1] - center[1]) for node_id in members) + 12.0)
        envelopes[community_id] = (center, radius)
    envelope_overlap_count = sum(
        hypot(left[0][0] - right[0][0], left[0][1] - right[0][1]) < left[1] + right[1]
        for left, right in combinations(envelopes.values(), 2)
    )
    lengths = [hypot(points[source][0] - points[target][0], points[source][1] - points[target][1]) for source, target in displayed_edges]
    normalized_lengths = [length / diagonal for length in lengths]
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in points}
    zero_length_edges = 0
    directions: dict[str, dict[str, tuple[float, float]]] = {node_id: {} for node_id in points}
    for (source, target), length in zip(displayed_edges, lengths):
        adjacency[source].add(target)
        adjacency[target].add(source)
        if length == 0:
            zero_length_edges += 1
            continue
        directions[source][target] = ((points[target][0] - points[source][0]) / length,
                                      (points[target][1] - points[source][1]) / length)
        directions[target][source] = (-directions[source][target][0], -directions[source][target][1])
    minimum_angles = []
    for neighbor_vectors in directions.values():
        if len(neighbor_vectors) >= 2:
            minimum_angles.append(min(
                degrees(acos(max(-1.0, min(1.0, left[0] * right[0] + left[1] * right[1]))))
                for left, right in combinations(neighbor_vectors.values(), 2)
            ))
    stress_values = []
    disconnected_pairs = 0
    for source in points:
        distances = {source: 0}
        queue = deque([source])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency[current]:
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)
        for target in points:
            if source >= target:
                continue
            if target not in distances:
                disconnected_pairs += 1
                continue
            hop_count = distances[target]
            normalized_distance = hypot(points[source][0] - points[target][0], points[source][1] - points[target][1]) / diagonal
            stress_values.append((normalized_distance - 0.1 * hop_count) ** 2 / hop_count ** 2)
    return {
        "actual_crossings": {**_rate(crossing_counts["proper"], eligible_crossing_pairs),
                             "touch_count": crossing_counts["touch"], "collinear_overlap_count": crossing_counts["collinear_overlap"]},
        "node_overlap": _rate(overlap_count, len(points) * (len(points) - 1) // 2),
        "community_envelope_overlap": _rate(envelope_overlap_count, len(envelopes) * (len(envelopes) - 1) // 2),
        "edge_length": {"denominator": len(normalized_lengths), "median": median(normalized_lengths) if normalized_lengths else None,
                        "p90": _percentile(normalized_lengths, 0.9), "missing_reason": None if normalized_lengths else "no_displayed_edges"},
        "incident_edge_angle": {"denominator": len(minimum_angles), "p10_degrees": _percentile(minimum_angles, 0.1),
                                "missing_reason": None if minimum_angles else "no_eligible_nodes"},
        "structural_stress": {"denominator": len(stress_values), "value": sum(stress_values) / len(stress_values) if stress_values else None,
                              "missing_reason": None if stress_values else "no_connected_pairs"},
        "counts": {"displayed_nodes": len(points), "displayed_edges": len(displayed_edges),
                   "displayed_communities": len(envelopes), "excluded_edges_missing_endpoint": excluded_missing_endpoint,
                   "excluded_communities_without_displayed_members": (
                       len(declared_community_ids - set(community_nodes)) if declared_community_ids is not None else None
                   ),
                   "excluded_self_loops": excluded_self_loop, "excluded_zero_length_edges_from_angles": zero_length_edges,
                   "excluded_edge_pairs_shared_endpoint_from_crossings": excluded_shared_endpoint_pairs,
                   "noncrossing_edge_pairs_zero_length": excluded_zero_length_pairs,
                   "excluded_disconnected_node_pairs_from_stress": disconnected_pairs},
    }
