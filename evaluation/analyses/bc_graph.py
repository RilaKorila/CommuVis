"""Measure participant regions and entire validated B/C Graph Views on the same display axes."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import dist, hypot, isfinite
from pathlib import Path
from statistics import mean, median
from typing import Any, Mapping

from evaluation.common.display_coordinates import DisplayCoordinateTransform
from evaluation.common.run_metadata import sha256_file
from evaluation.metrics.graph_readability import measure_graph_readability


READABILITY_FIELDS = (
    "actual_crossing_rate", "node_overlap_rate", "community_envelope_overlap_rate",
    "edge_length_median", "edge_length_p90", "incident_edge_angle_p10_degrees", "structural_stress",
)
GRAPH_FIELDS = (
    "graph_participant_distance_median", "graph_participant_distance_max",
    "graph_correspondence_rank", "graph_correspondence_reciprocal_rank",
    "graph_nonparticipant_separation_margin",
    *(f"{timestamp}_{region}_{metric}" for timestamp in ("source", "target")
      for region in ("participant", "full") for metric in READABILITY_FIELDS),
)


def _metric(value: float | None, denominator: int, missing_reason: str) -> dict[str, Any]:
    return {"value": value, "denominator": denominator if value is not None else 0,
            "missing_reason": None if value is not None else missing_reason}


def _snapshot_nodes(value: Mapping[str, Any], condition: str, timestamp: int) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    nodes = value.get("nodes")
    edges = value.get("edges") if condition == "B" else value.get("links")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError(f"{condition} Graph View node or edge array is missing")
    membership_key = "community_id" if condition == "B" else "communityId"
    mapped_nodes = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get("id"), str) or not node["id"]:
            raise ValueError(f"{condition} Graph View node ID is invalid")
        community_id = node.get(membership_key)
        if not isinstance(community_id, str) or not community_id:
            raise ValueError(f"{condition} Graph View community ID is invalid")
        if any(type(node.get(axis)) not in (int, float) or not isfinite(node[axis]) for axis in ("x", "y")):
            raise ValueError(f"{condition} Graph View node coordinate is invalid")
        mapped_nodes.append({"id": node["id"], "community_id": community_id,
                             "x": float(node["x"]), "y": float(node["y"])})
    mapped_edges = []
    for edge in edges:
        if not isinstance(edge, dict) or not isinstance(edge.get("source"), str) or not isinstance(edge.get("target"), str):
            raise ValueError(f"{condition} Graph View edge is invalid")
        mapped_edges.append({"source": edge["source"], "target": edge["target"]})
    if len({node["id"] for node in mapped_nodes}) != len(mapped_nodes):
        raise ValueError(f"{condition} Graph View node IDs are duplicated")
    return mapped_nodes, mapped_edges


def _flatten_readability(measured: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    result = {}
    for name, source in (
        ("actual_crossing_rate", "actual_crossings"),
        ("node_overlap_rate", "node_overlap"),
        ("community_envelope_overlap_rate", "community_envelope_overlap"),
        ("structural_stress", "structural_stress"),
    ):
        entry = measured[source]
        result[name] = {key: entry[key] for key in ("value", "denominator", "missing_reason")}
    for name, source, field in (
        ("edge_length_median", "edge_length", "median"),
        ("edge_length_p90", "edge_length", "p90"),
        ("incident_edge_angle_p10_degrees", "incident_edge_angle", "p10_degrees"),
    ):
        entry = measured[source]
        result[name] = {"value": entry[field], "denominator": entry["denominator"],
                        "missing_reason": entry["missing_reason"]}
    return result


def _centroid_metrics(
    source_nodes: list[Mapping[str, Any]], target_nodes: list[Mapping[str, Any]],
    event: Mapping[str, Any], transition_pairs: list[Mapping[str, Any]], display_transform: DisplayCoordinateTransform,
) -> dict[str, dict[str, Any]]:
    centroids = []
    for nodes in (source_nodes, target_nodes):
        points: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for node in nodes:
            points[node["community_id"]].append((node["x"], node["y"]))
        centroids.append({community: (mean(point[0] for point in members),
                                      mean(point[1] for point in members))
                          for community, members in points.items()})
    source_centroids, target_centroids = centroids
    source_participants = set(event["sourceCommunityIds"])
    target_participants = set(event["targetCommunityIds"])
    diagonal = hypot(display_transform.viewport.width, display_transform.viewport.height)
    def display_distance(first: tuple[float, float], second: tuple[float, float]) -> float:
        return dist(display_transform.to_pixel(*first), display_transform.to_pixel(*second)) / diagonal

    pair_distances = [display_distance(source_centroids[pair["source_community_id"]],
                                       target_centroids[pair["target_community_id"]])
                      for pair in transition_pairs
                      if pair["source_community_id"] in source_centroids
                      and pair["target_community_id"] in target_centroids]
    ranks, reciprocal_ranks, margins = [], [], []
    participants_complete = (source_participants <= source_centroids.keys()
                             and target_participants <= target_centroids.keys())
    if participants_complete:
        for anchors, targets, candidates, anchor_points, candidate_points in (
            (source_participants, target_participants, set(target_centroids), source_centroids, target_centroids),
            (target_participants, source_participants, set(source_centroids), target_centroids, source_centroids),
        ):
            for anchor in anchors:
                distances = {candidate: display_distance(anchor_points[anchor], candidate_points[candidate])
                             for candidate in candidates}
                for target in targets:
                    target_distance = distances[target]
                    less = sum(value < target_distance for value in distances.values())
                    equal = sum(value == target_distance for value in distances.values())
                    rank = less + (equal + 1) / 2
                    ranks.append(rank)
                    reciprocal_ranks.append(1 / rank)
                nonparticipants = candidates - targets
                if nonparticipants:
                    margins.append(min(distances[candidate] for candidate in nonparticipants)
                                   - max(distances[target] for target in targets))
    return {
        "graph_participant_distance_median": _metric(median(pair_distances) if pair_distances else None,
                                                     len(pair_distances), "participant_centroid_missing"),
        "graph_participant_distance_max": _metric(max(pair_distances) if pair_distances else None,
                                                  len(pair_distances), "participant_centroid_missing"),
        "graph_correspondence_rank": _metric(mean(ranks) if ranks else None, len(ranks),
                                              "true_participant_not_displayed" if not participants_complete else "rank_candidate_missing"),
        "graph_correspondence_reciprocal_rank": _metric(mean(reciprocal_ranks) if reciprocal_ranks else None,
                                                        len(reciprocal_ranks),
                                                        "true_participant_not_displayed" if not participants_complete else "rank_candidate_missing"),
        "graph_nonparticipant_separation_margin": _metric(mean(margins) if margins else None, len(margins),
                                                            "true_participant_not_displayed" if not participants_complete
                                                            else "nonparticipant_candidate_missing"),
    }


def measure_graph_views(
    event: Mapping[str, Any], transition_pairs: list[Mapping[str, Any]],
    b_record: Mapping[str, Any], c_record: Mapping[str, Any],
    *, display_transform: DisplayCoordinateTransform, marker_diameter_px: float,
) -> tuple[dict[str, dict[str, dict[str, Any]]], Mapping[str, Any] | None, Mapping[str, Any] | None]:
    """Compute rendering metrics for conditions B and C after verifying Graph View reproduction."""

    if c_record["analysis_scope"] != "global_and_graph":
        unavailable = {name: _metric(None, 0, "graph_view_replay_unverified") for name in GRAPH_FIELDS}
        return {"B": unavailable, "C": dict(unavailable)}, None, None
    timestamps = tuple(c_record.get("timestamps", []))
    b_snapshots = b_record["layout"].get("snapshots")
    if not isinstance(b_snapshots, list) or {row.get("timestamp") for row in b_snapshots} != set(timestamps):
        raise ValueError("B Graph View timestamps differ from verified C")
    b_by_timestamp = {row["timestamp"]: row for row in b_snapshots}
    artifacts = c_record["normal_artifacts"]
    c_paths = artifacts.get("graph_views")
    c_hashes = artifacts.get("graph_view_sha256")
    if not isinstance(c_paths, dict) or not isinstance(c_hashes, dict):
        raise ValueError("verified C Graph View paths or hashes are missing")
    views = {"B": {}, "C": {}}
    for timestamp in timestamps:
        key = str(timestamp)
        path = Path(c_paths[key])
        if c_hashes.get(key) != sha256_file(path):
            raise ValueError("normal C Graph View changed after verification")
        views["B"][timestamp] = _snapshot_nodes(b_by_timestamp[timestamp], "B", timestamp)
        views["C"][timestamp] = _snapshot_nodes(json.loads(path.read_text(encoding="utf-8")), "C", timestamp)
        for condition in ("B", "C"):
            nodes, edges = views[condition][timestamp]
            if Counter(tuple(sorted((edge["source"], edge["target"]))) for edge in edges) != Counter(
                    tuple(sorted((edge["source"], edge["target"]))) for edge in views["B"][timestamp][1]):
                raise ValueError("B/C Graph View edge sets differ")
    viewport = display_transform.viewport
    metrics = {}
    audit_counts = {}
    for condition in ("B", "C"):
        source_nodes, _ = views[condition][event["sourceTimestamp"]]
        target_nodes, _ = views[condition][event["targetTimestamp"]]
        condition_metrics = _centroid_metrics(source_nodes, target_nodes, event, transition_pairs, display_transform)
        visible_source_ids = {node["community_id"] for node in source_nodes}
        visible_target_ids = {node["community_id"] for node in target_nodes}
        condition_counts = {"participant_visibility": {
            "canonical_transition_pair_count": len(transition_pairs),
            "visible_transition_pair_count": sum(
                pair["source_community_id"] in visible_source_ids
                and pair["target_community_id"] in visible_target_ids
                for pair in transition_pairs),
            "missing_source_participant_pair_count": sum(
                pair["source_community_id"] not in visible_source_ids for pair in transition_pairs),
            "missing_target_participant_pair_count": sum(
                pair["target_community_id"] not in visible_target_ids for pair in transition_pairs),
        }}
        for label, timestamp, participant_ids in (
            ("source", event["sourceTimestamp"], set(event["sourceCommunityIds"])),
            ("target", event["targetTimestamp"], set(event["targetCommunityIds"])),
        ):
            nodes, edges = views[condition][timestamp]
            for region, included_ids in (("participant", participant_ids),
                                         ("full", {node["community_id"] for node in nodes})):
                selected_nodes = [node for node in nodes if node["community_id"] in included_ids]
                selected_ids = {node["id"] for node in selected_nodes}
                selected_edges = [edge for edge in edges if edge["source"] in selected_ids and edge["target"] in selected_ids]
                measured = measure_graph_readability(selected_nodes, selected_edges, display_transform,
                                                     marker_diameter_px=marker_diameter_px,
                                                     declared_community_ids=included_ids)
                condition_metrics.update({f"{label}_{region}_{name}": item
                                          for name, item in _flatten_readability(measured).items()})
                condition_counts[f"{label}_{region}"] = {
                    **measured["counts"],
                    "actual_crossing_count": measured["actual_crossings"]["count"],
                    "touch_count": measured["actual_crossings"]["touch_count"],
                    "collinear_overlap_count": measured["actual_crossings"]["collinear_overlap_count"],
                }
        metrics[condition] = condition_metrics
        audit_counts[condition] = condition_counts
    return metrics, {"x_axis": asdict(display_transform.x_axis),
                     "y_axis": asdict(display_transform.y_axis),
                     "viewport": asdict(viewport), "marker_diameter_px": marker_diameter_px,
                     "axis_scope": "fixed-across-B-and-C-Graph-Views"}, audit_counts
