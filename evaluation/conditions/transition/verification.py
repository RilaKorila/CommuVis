"""Compare the coefficient 1 rerun against the saved condition C coordinates, metrics and Graph View."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import isclose
from typing import Any, Mapping

from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.conditions.shared_window.global_layout import SharedWindowGlobalLayout
from evaluation.conditions.shared_window.snapshot_layout import layout_shared_window_snapshots
from evaluation.conditions.transition.artifacts import METRIC_COLUMNS, NormalConditionArtifacts
from evaluation.conditions.transition.replay import replay_transition_optimization


@dataclass(frozen=True)
class TransitionVerification:
    global_coordinates_match: bool
    metrics_match: bool
    graph_view_match: bool
    max_global_coordinate_delta: float
    max_metric_delta: float
    max_graph_coordinate_delta: float
    discrepancies: tuple[str, ...]
    replay_metrics: tuple[Mapping[str, float | int], ...]


def verify_transition_replay(
    artifacts: NormalConditionArtifacts,
    b_record: Mapping[str, Any],
    *,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 1e-6,
) -> TransitionVerification:
    """Use the C artifacts as authoritative and record disagreement with the rerun as a reason for missing results."""

    graph = build_shared_window_community_graph(artifacts.window_inputs)
    replay = replay_transition_optimization(graph)
    differences: list[str] = []
    global_deltas = [
        abs(replay.final_coordinates[node_id][axis] - artifacts.final_coordinates[node_id][axis])
        for node_id in artifacts.final_coordinates for axis in (0, 1)
    ]
    global_match = all(
        isclose(replay.final_coordinates[node_id][axis], artifacts.final_coordinates[node_id][axis],
                abs_tol=absolute_tolerance, rel_tol=relative_tolerance)
        for node_id in artifacts.final_coordinates for axis in (0, 1)
    )
    if not global_match:
        differences.append("normal C final Global Layout coordinates differ from coefficient-1 replay")
    if len(replay.metrics) != len(artifacts.metrics):
        differences.append(f"normal C metrics iteration count differs: {len(artifacts.metrics)} vs {len(replay.metrics)}")
    metric_deltas = []
    metrics_match = len(replay.metrics) == len(artifacts.metrics)
    for actual, expected in zip(artifacts.metrics, replay.metrics):
        if actual["iteration"] != expected["iteration"]:
            metrics_match = False
        for column in METRIC_COLUMNS:
            metric_deltas.append(abs(actual[column] - expected[column]))
            if not isclose(actual[column], expected[column], abs_tol=absolute_tolerance, rel_tol=relative_tolerance):
                metrics_match = False
    if not metrics_match:
        differences.append("normal C iteration metrics differ from coefficient-1 replay")

    replay_global_layout = SharedWindowGlobalLayout(
        graph.initial_coordinates, replay.final_coordinates,
        graph.structural_edges, graph.transition_edges, 1.0, len(replay.metrics) - 1,
    )
    replay_snapshots = layout_shared_window_snapshots(
        artifacts.window_inputs, replay_global_layout, fallback_seed=b_record["fallback_seed"],
    )
    graph_match = True
    graph_deltas = []
    for snapshot in replay_snapshots:
        coordinates_match = True
        normal_projection = artifacts.window_inputs.projections[snapshot.timestamp]
        normal_nodes = {node["id"]: node for node in normal_projection["nodes"]}
        if set(normal_nodes) != set(snapshot.node_coordinates):
            graph_match = False
            differences.append(f"timestamp {snapshot.timestamp}: Graph View node IDs differ")
            continue
        normal_edges = Counter(tuple(sorted((edge["source"], edge["target"]))) for edge in normal_projection["links"])
        replay_edges = Counter(tuple(sorted(edge)) for edge in snapshot.edges)
        if normal_edges != replay_edges:
            graph_match = False
            differences.append(f"timestamp {snapshot.timestamp}: Graph View edges differ")
        for node_id, point in snapshot.node_coordinates.items():
            normal_node = normal_nodes[node_id]
            if normal_node.get("communityId") != snapshot.node_community_ids[node_id] or normal_node.get("dynamicCommunityId") != snapshot.node_dynamic_community_ids[node_id]:
                graph_match = False
                differences.append(f"timestamp {snapshot.timestamp}: node {node_id} membership differs")
            for axis, key in enumerate(("x", "y")):
                graph_deltas.append(abs(point[axis] - normal_node[key]))
                if not isclose(point[axis], normal_node[key], abs_tol=absolute_tolerance, rel_tol=relative_tolerance):
                    graph_match = False
                    coordinates_match = False
        if not coordinates_match:
            differences.append(f"timestamp {snapshot.timestamp}: Graph View coordinates differ")
    return TransitionVerification(
        global_match, metrics_match, graph_match,
        max(global_deltas, default=0.0),
        max(metric_deltas, default=0.0),
        max(graph_deltas, default=0.0),
        tuple(differences), replay.metrics,
    )
