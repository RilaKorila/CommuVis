"""Verify that the saved condition C output and the condition B input refer to the same run inputs."""

from __future__ import annotations

from collections import Counter
import csv
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from typing import Any, Mapping

from evaluation.common.run_metadata import sha256_file
from evaluation.conditions.shared_window.global_layout import SharedWindowGlobalLayout
from evaluation.conditions.shared_window.snapshot_layout import layout_shared_window_snapshots
from evaluation.datasets.window_inputs import WindowInputs, WeightedCommunityEdge, load_window_inputs
from evaluation.layout.optimizer import LayoutOptimizationSettings


METRIC_COLUMNS = (
    "stress", "crossing_loss", "overlap_penalty", "angular_loss",
    "edge_length_deviation", "transition_displacement", "total_loss",
)


@dataclass(frozen=True)
class NormalConditionArtifacts:
    window_inputs: WindowInputs
    initial_path: Path
    final_path: Path
    metrics_path: Path
    final_coordinates: Mapping[str, tuple[float, float]]
    metrics: tuple[Mapping[str, float | int], ...]


class NormalMetricsDivergenceError(ValueError):
    """Record the first non-finite value in the standard condition C metrics CSV and the preceding row."""

    def __init__(self, iteration: int, last_finite_metrics: Mapping[str, float | int] | None) -> None:
        self.iteration = iteration
        self.last_finite_metrics = dict(last_finite_metrics) if last_finite_metrics is not None else None
        super().__init__(f"normal C metrics became nonfinite at iteration {iteration}")


def _pairs(edges: tuple[WeightedCommunityEdge, ...]) -> Counter[tuple[str, str]]:
    return Counter({tuple(sorted((edge.source, edge.target))): edge.weight for edge in edges})


def _record_pairs(raw_edges: list[dict[str, Any]]) -> Counter[tuple[str, str]]:
    return Counter({tuple(sorted((edge["source"], edge["target"]))): edge["weight"] for edge in raw_edges})


def _global_coordinates(payload: Mapping[str, Any], path: Path) -> dict[str, tuple[float, float]]:
    nodes = payload.get("nodes")
    if not isinstance(nodes, list):
        raise ValueError(f"{path}: Global Layout nodes are missing")
    coordinates: dict[str, tuple[float, float]] = {}
    for node in nodes:
        node_id = node["id"]
        point = (node["x"], node["y"])
        if not isinstance(node_id, str) or node_id in coordinates or node.get("metanodeId") != node_id:
            raise ValueError(f"{path}: invalid or duplicate MetaNode ID")
        if any(type(value) not in (int, float) or not isfinite(value) for value in point):
            raise ValueError(f"{path}: nonfinite MetaNode coordinate")
        coordinates[node_id] = (float(point[0]), float(point[1]))
    return coordinates


def _link_pairs(payload: Mapping[str, Any], name: str) -> Counter[tuple[str, str]]:
    links = payload.get(name)
    if not isinstance(links, list):
        raise ValueError(f"Global Layout {name} is missing")
    return Counter(tuple(sorted((link["source"], link["target"]))) for link in links)


def _load_metrics(path: Path, window_id: str) -> tuple[Mapping[str, float | int], ...]:
    with path.open(encoding="utf-8", newline="") as input_file:
        reader = csv.DictReader(input_file)
        expected_columns = ("window_id", "iteration", *METRIC_COLUMNS)
        if tuple(reader.fieldnames or ()) != expected_columns:
            raise ValueError(f"{path}: unexpected optimization metrics columns")
        rows = []
        for row in reader:
            if row["window_id"] != window_id:
                continue
            iteration = int(row["iteration"])
            values = {column: float(row[column]) for column in METRIC_COLUMNS}
            if any(not isfinite(value) for value in values.values()):
                raise NormalMetricsDivergenceError(iteration, rows[-1] if rows else None)
            rows.append({"iteration": iteration, **values})
    if [row["iteration"] for row in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: selected window iterations are not contiguous from zero")
    if not rows:
        raise ValueError(f"{path}: selected window has no metrics")
    return tuple(rows)


def _validate_b_snapshots(
    b_record: Mapping[str, Any],
    window_inputs: WindowInputs,
    initial_coordinates: Mapping[str, tuple[float, float]],
    final_coordinates: Mapping[str, tuple[float, float]],
) -> None:
    """Check each B Graph View against the layout reproduced with the same input and seed and against the elements shown in C."""

    saved_snapshots = b_record["layout"].get("snapshots")
    if not isinstance(saved_snapshots, list) or len(saved_snapshots) != len(window_inputs.timestamps):
        raise ValueError("condition B Graph View snapshots are missing or incomplete")
    global_layout = SharedWindowGlobalLayout(
        initial_coordinates, final_coordinates,
        window_inputs.structural_edges, window_inputs.transition_edges,
        0.0, LayoutOptimizationSettings().iterations,
    )
    expected_snapshots = layout_shared_window_snapshots(
        window_inputs, global_layout, fallback_seed=b_record["fallback_seed"],
    )
    dynamic_id_by_local = {
        (community["timestamp"], community["communityId"]): community["dynamicCommunityId"]
        for community in window_inputs.canonical_graph["communities"]
        if community["timestamp"] in window_inputs.timestamps
    }
    for saved, expected in zip(saved_snapshots, expected_snapshots):
        timestamp = expected.timestamp
        if not isinstance(saved, dict) or type(saved.get("timestamp")) is not int or saved["timestamp"] != timestamp:
            raise ValueError(f"timestamp {timestamp}: condition B Graph View timestamp differs")
        source_snapshot = window_inputs.snapshots[timestamp]
        expected_nodes = [
            {
                "id": node_id,
                "community_id": expected.node_community_ids[node_id],
                "dynamic_community_id": expected.node_dynamic_community_ids[node_id],
                "x": point[0], "y": point[1],
            }
            for node_id, point in sorted(expected.node_coordinates.items())
        ]
        expected_record = {
            "timestamp": timestamp,
            "communities": [
                {
                    "community_id": community_id,
                    "dynamic_community_id": dynamic_id_by_local[(timestamp, community_id)],
                    "node_ids": list(source_snapshot.communities[community_id]),
                    "x": center[0], "y": center[1],
                    "fallback": expected.community_fallbacks[community_id],
                }
                for community_id, center in expected.community_coordinates.items()
            ],
            "nodes": expected_nodes,
            "edges": [{"source": source, "target": target} for source, target in expected.edges],
        }
        projection = window_inputs.projections[timestamp]
        normal_nodes = {node["id"]: node for node in projection["nodes"]}
        if len(normal_nodes) != len(projection["nodes"]) or set(normal_nodes) != set(expected.node_coordinates):
            raise ValueError(f"timestamp {timestamp}: normal C and condition B Graph View node IDs differ")
        for node in expected_nodes:
            normal_node = normal_nodes[node["id"]]
            if (normal_node["communityId"], normal_node["dynamicCommunityId"]) != (
                node["community_id"], node["dynamic_community_id"]
            ):
                raise ValueError(f"timestamp {timestamp}: normal C and condition B Graph View membership differs")
        normal_edges = Counter(tuple(sorted((edge["source"], edge["target"]))) for edge in projection["links"])
        b_edges = Counter(tuple(sorted(edge)) for edge in expected.edges)
        if normal_edges != b_edges:
            raise ValueError(f"timestamp {timestamp}: normal C and condition B Graph View edges differ")
        for rows in (saved.get("communities"), saved.get("nodes")):
            if not isinstance(rows, list) or any(
                not isinstance(row, dict) or any(
                    type(row.get(axis)) not in (int, float) or not isfinite(row[axis])
                    for axis in ("x", "y")
                )
                for row in rows
            ):
                raise ValueError(f"timestamp {timestamp}: condition B Graph View coordinates are invalid")
        if saved != expected_record:
            raise ValueError(f"timestamp {timestamp}: condition B Graph View differs from its input and layout")


def load_normal_condition_artifacts(
    input_directory: Path,
    layout_root: Path,
    b_record: Mapping[str, Any],
) -> NormalConditionArtifacts:
    """Read C without modifying it and verify that B uses the same window, Bone and initialization."""

    if b_record.get("condition") != "B" or b_record.get("status") != "success":
        raise ValueError("successful condition B record required")
    window_id, mode = b_record["window"], b_record["mode"]
    window_inputs = load_window_inputs(input_directory, layout_root, window_id, mode)
    manifest = json.loads((layout_root / "window-manifest.json").read_text(encoding="utf-8"))
    window_entry = next(entry for entry in manifest["windows"] if entry["windowId"] == window_id)
    layout_directory = layout_root / window_entry["layoutPaths"][mode]
    initial_path = layout_directory / "graph-global-before.json"
    final_path = layout_directory / "graph-global-after.json"
    metrics_path = layout_root / "optimization-metrics" / mode / "layout-optimization-metrics.csv"
    initial_payload = json.loads(initial_path.read_text(encoding="utf-8"))
    final_payload = json.loads(final_path.read_text(encoding="utf-8"))
    initial_coordinates = _global_coordinates(initial_payload, initial_path)
    final_coordinates = _global_coordinates(final_payload, final_path)
    if initial_coordinates != dict(window_inputs.bone_coordinates) or set(final_coordinates) != set(initial_coordinates):
        raise ValueError("normal Global Layout initial/final Bone IDs or initial coordinates differ")
    if initial_payload.get("metadata", {}).get("boneExtraction") != final_payload.get("metadata", {}).get("boneExtraction"):
        raise ValueError("normal Global Layout Bone metadata differs before/after")
    expected_structural = Counter(_pairs(window_inputs.structural_edges).keys())
    expected_transition = Counter(_pairs(window_inputs.transition_edges).keys())
    for payload in (initial_payload, final_payload):
        if _link_pairs(payload, "structural_links") != expected_structural:
            raise ValueError("normal structural edge set differs from window input")
        if _link_pairs(payload, "transition_links") != expected_transition:
            raise ValueError("normal transition edge set differs from window input")
    b_hashes = b_record.get("input_hashes", {})
    for name, path in (
        ("community-transition-graph.json", layout_root / "community-transition-graph.json"),
        ("window-manifest.json", layout_root / "window-manifest.json"),
        ("graph-global-before", initial_path),
    ):
        if b_hashes.get(name) != sha256_file(path):
            raise ValueError(f"condition B input hash differs: {name}")
    for timestamp in window_inputs.timestamps:
        for kind in ("communities", "graph"):
            path = input_directory / f"{kind}-{timestamp}.txt"
            if b_hashes.get(f"{kind}-{timestamp}") != sha256_file(path):
                raise ValueError(f"condition B input hash differs: {kind}-{timestamp}")
    b_layout = b_record["layout"]
    b_communities = b_layout["communities"]
    b_initial_coordinates = {
        node["dynamic_community_id"]: (node["initial_x"], node["initial_y"])
        for node in b_communities
    }
    b_final_coordinates = {
        node["dynamic_community_id"]: (node["x"], node["y"])
        for node in b_communities
    }
    if len(b_communities) != len(b_initial_coordinates) or set(b_final_coordinates) != set(initial_coordinates):
        raise ValueError("condition B Global Layout community IDs differ from normal C")
    if any(
        type(value) not in (int, float) or not isfinite(value)
        for point in b_final_coordinates.values() for value in point
    ):
        raise ValueError("condition B Global Layout coordinates are invalid")
    if b_initial_coordinates != initial_coordinates:
        raise ValueError("condition B initial Global Layout differs from normal C")
    if _record_pairs(b_layout["structural_edges"]) != _pairs(window_inputs.structural_edges):
        raise ValueError("condition B structural edges differ from normal C input")
    if _record_pairs(b_layout["transition_edges"]) != _pairs(window_inputs.transition_edges):
        raise ValueError("condition B transition edges differ from normal C input")
    settings = LayoutOptimizationSettings()
    b_optimizer = b_record["optimizer"]
    expected_weights = {
        "stress": settings.weight_stress,
        "ideal_edge_length": settings.weight_ideal_edge_length,
        "angular": settings.weight_angular,
        "crossing": settings.weight_crossing,
        "overlap": settings.weight_overlap,
        "transition": 0.0,
    }
    if (
        b_optimizer.get("weights") != expected_weights
        or b_optimizer.get("iterations") != settings.iterations
        or b_optimizer.get("learning_rate") != settings.learning_rate
        or b_optimizer.get("boundary_learning_rate") != settings.boundary_learning_rate
        or b_optimizer.get("angular_delta") != settings.angular_delta
        or b_optimizer.get("adoption_rule") != "final_iteration"
        or b_record.get("adopted_iteration") != settings.iterations
        or b_layout.get("transition_weight") != 0.0
    ):
        raise ValueError("condition B optimizer settings differ from normal-run contract")
    _validate_b_snapshots(b_record, window_inputs, b_initial_coordinates, b_final_coordinates)
    metrics = _load_metrics(metrics_path, window_id)
    return NormalConditionArtifacts(
        window_inputs, initial_path, final_path, metrics_path, final_coordinates, metrics,
    )
