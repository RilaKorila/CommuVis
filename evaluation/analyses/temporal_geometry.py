"""Temporal stability metrics for the saved Graph Views of conditions A and B."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from math import hypot
from statistics import mean, median
from typing import Mapping

from evaluation.common.display_coordinates import DisplayCoordinateTransform


@dataclass(frozen=True)
class NodeGeometry:
    community_id: str
    dynamic_community_id: str
    x: float
    y: float


@dataclass(frozen=True)
class CommunityGeometry:
    community_id: str
    node_ids: tuple[str, ...]
    reference_x: float
    reference_y: float


@dataclass(frozen=True)
class GraphSnapshot:
    timestamp: int
    nodes: Mapping[str, NodeGeometry]
    communities: Mapping[str, CommunityGeometry]  # dynamic community ID -> geometry
    edges: tuple[tuple[str, str], ...]


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * fraction
    lower = int(index)
    return ordered[lower] * (1 - (index - lower)) + ordered[min(lower + 1, len(ordered) - 1)] * (index - lower)


def _distribution(values: list[float], *, summary: str = "median") -> dict[str, float | int | str | None]:
    if summary not in ("median", "mean"):
        raise ValueError("unsupported distribution summary")
    return {
        "value": (median(values) if summary == "median" else mean(values)) if values else None,
        "p90": _percentile(values, 0.9),
        "denominator": len(values),
        "missing_reason": None if values else "no_eligible_entities",
    }


def _pixel_point(x: float, y: float, transform: DisplayCoordinateTransform) -> tuple[float, float]:
    return transform.to_pixel(x, y)


def _centroids(snapshot: GraphSnapshot, transform: DisplayCoordinateTransform) -> dict[str, tuple[float, float]]:
    centroids = {}
    for dynamic_id, community in snapshot.communities.items():
        points = [_pixel_point(snapshot.nodes[node_id].x, snapshot.nodes[node_id].y, transform)
                  for node_id in community.node_ids]
        if not points:
            raise ValueError(f"community {dynamic_id} has no displayed members")
        centroids[dynamic_id] = (mean(point[0] for point in points), mean(point[1] for point in points))
    return centroids


def _induced_neighbors(snapshot: GraphSnapshot, node_ids: set[str]) -> dict[str, set[str]]:
    neighbors = {node_id: set() for node_id in node_ids}
    for source, target in snapshot.edges:
        if source in node_ids and target in node_ids:
            neighbors[source].add(target)
            neighbors[target].add(source)
    return neighbors


def _invariant_communities(before: GraphSnapshot, after: GraphSnapshot,
                           dynamic_ids: set[str]) -> set[str]:
    invariant = set()
    for dynamic_id in dynamic_ids:
        before_nodes = set(before.communities[dynamic_id].node_ids)
        after_nodes = set(after.communities[dynamic_id].node_ids)
        if before_nodes != after_nodes:
            continue
        if any(before.nodes[node_id].dynamic_community_id != dynamic_id
               or after.nodes[node_id].dynamic_community_id != dynamic_id for node_id in before_nodes):
            continue
        if _induced_neighbors(before, before_nodes) == _induced_neighbors(after, after_nodes):
            invariant.add(dynamic_id)
    return invariant


def measure_temporal_geometry(
    before: GraphSnapshot,
    after: GraphSnapshot,
    eligible_dynamic_ids: set[str],
    transform: DisplayCoordinateTransform,
) -> dict[str, object]:
    """Measure screen-space differences at consecutive timestamps on a shared display scale. Supply the evaluation subset after generation."""

    if before.timestamp >= after.timestamp:
        raise ValueError("snapshots must be in increasing timestamp order")
    if not eligible_dynamic_ids.issubset(before.communities) or not eligible_dynamic_ids.issubset(after.communities):
        raise ValueError("eligible dynamic IDs must occur at both timestamps")
    diagonal = hypot(transform.viewport.width, transform.viewport.height)
    before_centroids = _centroids(before, transform)
    after_centroids = _centroids(after, transform)
    centroid_movements = {
        dynamic_id: hypot(before_centroids[dynamic_id][0] - after_centroids[dynamic_id][0],
                          before_centroids[dynamic_id][1] - after_centroids[dynamic_id][1]) / diagonal
        for dynamic_id in sorted(eligible_dynamic_ids)
    }
    reference_movements = {}
    for dynamic_id in sorted(eligible_dynamic_ids):
        first = before.communities[dynamic_id]
        second = after.communities[dynamic_id]
        first_pixel = _pixel_point(first.reference_x, first.reference_y, transform)
        second_pixel = _pixel_point(second.reference_x, second.reference_y, transform)
        reference_movements[dynamic_id] = hypot(first_pixel[0] - second_pixel[0],
                                                first_pixel[1] - second_pixel[1]) / diagonal

    shared_nodes = sorted(set(before.nodes) & set(after.nodes))
    node_movements: dict[str, dict[str, float]] = {"unchanged_membership": {}, "changed_membership": {}}
    for node_id in shared_nodes:
        first = before.nodes[node_id]
        second = after.nodes[node_id]
        if first.dynamic_community_id not in eligible_dynamic_ids or second.dynamic_community_id not in eligible_dynamic_ids:
            continue
        first_pixel = _pixel_point(first.x, first.y, transform)
        second_pixel = _pixel_point(second.x, second.y, transform)
        kind = "unchanged_membership" if first.dynamic_community_id == second.dynamic_community_id else "changed_membership"
        node_movements[kind][node_id] = hypot(first_pixel[0] - second_pixel[0],
                                             first_pixel[1] - second_pixel[1]) / diagonal

    relative_changes = {}
    for first_id, second_id in combinations(sorted(eligible_dynamic_ids), 2):
        before_distance = hypot(before_centroids[first_id][0] - before_centroids[second_id][0],
                                before_centroids[first_id][1] - before_centroids[second_id][1])
        after_distance = hypot(after_centroids[first_id][0] - after_centroids[second_id][0],
                               after_centroids[first_id][1] - after_centroids[second_id][1])
        relative_changes[f"{first_id}|{second_id}"] = abs(after_distance - before_distance) / diagonal

    invariant_ids = _invariant_communities(before, after, eligible_dynamic_ids)
    invariant_node_movements = {
        node_id: node_movements["unchanged_membership"][node_id]
        for dynamic_id in sorted(invariant_ids)
        for node_id in before.communities[dynamic_id].node_ids
    }
    return {
        "metrics": {
            "community_centroid_movement": _distribution(list(centroid_movements.values())),
            "community_reference_movement": _distribution(list(reference_movements.values())),
            "common_node_movement_unchanged_membership": _distribution(list(node_movements["unchanged_membership"].values())),
            "common_node_movement_changed_membership": _distribution(list(node_movements["changed_membership"].values())),
            "relative_community_distance_change": _distribution(list(relative_changes.values()), summary="mean"),
            "invariant_community_centroid_movement": _distribution([centroid_movements[dynamic_id] for dynamic_id in sorted(invariant_ids)]),
            "invariant_node_movement": _distribution(list(invariant_node_movements.values())),
        },
        "details": {
            "community_centroid_movement": centroid_movements,
            "community_reference_movement": reference_movements,
            "common_node_movement": node_movements,
            "relative_community_distance_change": relative_changes,
            "invariant_dynamic_community_ids": sorted(invariant_ids),
            "invariant_node_movement": invariant_node_movements,
        },
    }
