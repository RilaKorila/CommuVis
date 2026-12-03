"""Apply the same display settings and metrics to saved A, B and C Graph Views."""

from __future__ import annotations

from dataclasses import asdict
import json
from math import isfinite
from pathlib import Path
from typing import Any, Mapping

from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport
from evaluation.common.run_metadata import sha256_file
from evaluation.metrics.graph_readability import measure_graph_readability


def _object(value: Any, description: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{description} must be an object")
    return value


def _array(value: Any, description: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{description} must be an array")
    return value


def _identifier(value: Any, description: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{description} must be a nonempty string")
    return value


def _coordinate(value: Any, description: str) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{description} must be a finite number")
    return value


def _validate_snapshot(snapshot: Mapping[str, Any], condition: str) -> None:
    nodes = _array(snapshot.get("nodes"), "nodes")
    edges = _array(snapshot.get("edges"), "edges")
    for index, value in enumerate(nodes):
        node = _object(value, f"nodes[{index}]")
        _identifier(node.get("id"), f"nodes[{index}].id")
        membership_key = "communityId" if condition == "C" else "community_id"
        _identifier(node.get(membership_key), f"nodes[{index}].{membership_key}")
        _coordinate(node.get("x"), f"nodes[{index}].x")
        _coordinate(node.get("y"), f"nodes[{index}].y")
    for index, value in enumerate(edges):
        edge = _object(value, f"edges[{index}]")
        _identifier(edge.get("source"), f"edges[{index}].source")
        _identifier(edge.get("target"), f"edges[{index}].target")
    if condition in ("A", "B"):
        communities = _array(snapshot.get("communities"), "communities")
        community_ids = set()
        declared_membership = {}
        for index, value in enumerate(communities):
            community = _object(value, f"communities[{index}]")
            community_id = _identifier(community.get("community_id"), f"communities[{index}].community_id")
            if community_id in community_ids:
                raise ValueError("community IDs must be unique")
            community_ids.add(community_id)
            for node_id in _array(community.get("node_ids"), f"communities[{index}].node_ids"):
                node_id = _identifier(node_id, f"communities[{index}].node_ids member")
                if node_id in declared_membership:
                    raise ValueError("node appears in multiple communities")
                declared_membership[node_id] = community_id
        node_membership = {node["id"]: node["community_id"] for node in nodes}
        if len(node_membership) != len(nodes) or node_membership != declared_membership:
            raise ValueError("displayed node membership differs from community node_ids")


def load_display_settings(path: Path) -> tuple[DisplayCoordinateTransform, float]:
    """Load the plot area, axes and marker diameter held fixed across conditions."""

    settings = _object(json.loads(path.read_text(encoding="utf-8")), "display settings")
    for axis_name in ("x_axis", "y_axis"):
        axis = _object(settings.get(axis_name), axis_name)
        for key in ("minimum", "maximum"):
            _coordinate(axis.get(key), f"{axis_name}.{key}")
    viewport = _object(settings.get("viewport"), "viewport")
    for key in ("left", "top", "width", "height"):
        _coordinate(viewport.get(key), f"viewport.{key}")
    _coordinate(settings.get("marker_diameter_px"), "marker_diameter_px")
    transform = DisplayCoordinateTransform(
        AxisRange(**settings["x_axis"]), AxisRange(**settings["y_axis"]),
        PixelViewport(**settings["viewport"]),
    )
    diameter = settings["marker_diameter_px"]
    return transform, diameter


def _snapshot_from_source(payload: Mapping[str, Any], condition: str, timestamp: int) -> Mapping[str, Any]:
    if condition == "A":
        if (payload.get("schema_version") != "independent-layout/v2" or payload.get("condition") != "A"
                or payload.get("status") != "success" or type(payload.get("timestamp")) is not int
                or payload["timestamp"] != timestamp):
            raise ValueError("condition A record does not match requested snapshot")
        return _object(payload.get("layout"), "condition A layout")
    if condition == "B":
        if (payload.get("schema_version") != "shared-window-layout/v1" or payload.get("condition") != "B"
                or payload.get("status") != "success"):
            raise ValueError("successful condition B record required")
        layout = _object(payload.get("layout"), "condition B layout")
        snapshots = []
        for value in _array(layout.get("snapshots"), "condition B snapshots"):
            snapshot = _object(value, "condition B snapshot")
            if type(snapshot.get("timestamp")) is not int or snapshot["timestamp"] < 0:
                raise ValueError("condition B snapshot timestamp must be a nonnegative integer")
            if snapshot["timestamp"] == timestamp:
                snapshots.append(snapshot)
        if len(snapshots) != 1:
            raise ValueError("condition B snapshot must occur exactly once")
        return snapshots[0]
    if condition == "C":
        if "layout" in payload or not isinstance(payload.get("nodes"), list) or not isinstance(payload.get("links"), list):
            raise ValueError("condition C requires a normal graph-<timestamp>.json artifact")
        return {"nodes": payload["nodes"], "edges": payload["links"]}
    raise ValueError("condition must be A, B or C")


def create_readability_record(
    source_paths: Mapping[int, Path], *, condition: str, dataset: str,
    display_settings_path: Path, window: str | None = None, mode: str | None = None,
    canonical_graph_path: Path | None = None,
) -> dict[str, Any]:
    """Record rendering metrics per snapshot while preserving source artifacts."""

    if condition not in ("A", "B", "C") or not dataset.strip() or not source_paths:
        raise ValueError("condition, dataset and at least one snapshot are required")
    if condition in ("B", "C") and (not window or not mode):
        raise ValueError("B/C require window and mode")
    if condition == "C" and canonical_graph_path is None:
        raise ValueError("C requires the canonical graph to count communities without displayed members")
    transform, diameter = load_display_settings(display_settings_path)
    if condition == "A" and (window is not None or mode is not None):
        raise ValueError("condition A generation is independent of window and mode")
    canonical_graph = (_object(json.loads(canonical_graph_path.read_text(encoding="utf-8")), "canonical graph")
                       if canonical_graph_path else None)
    if canonical_graph is not None:
        _array(canonical_graph.get("timestamps"), "canonical timestamps")
        for index, value in enumerate(_array(canonical_graph.get("communities"), "canonical communities")):
            community = _object(value, f"canonical communities[{index}]")
            _identifier(community.get("communityId"), f"canonical communities[{index}].communityId")
            if type(community.get("timestamp")) is not int:
                raise ValueError(f"canonical communities[{index}].timestamp must be an integer")
            for node_id in _array(community.get("nodeIds"), f"canonical communities[{index}].nodeIds"):
                _identifier(node_id, f"canonical communities[{index}].nodeIds member")
    records = []
    for timestamp, path in sorted(source_paths.items()):
        if type(timestamp) is not int or timestamp < 0:
            raise ValueError("snapshot timestamps must be nonnegative integers")
        payload = _object(json.loads(path.read_text(encoding="utf-8")), "source record")
        if condition == "B" and (payload.get("window"), payload.get("mode"), payload.get("dataset")) != (window, mode, dataset):
            raise ValueError("condition B record identity differs from requested analysis")
        if condition == "A" and payload.get("dataset") != dataset:
            raise ValueError("condition A record dataset differs from requested analysis")
        snapshot = _snapshot_from_source(payload, condition, timestamp)
        _validate_snapshot(snapshot, condition)
        nodes = snapshot["nodes"]
        edges = snapshot["edges"]
        if condition == "C":
            if timestamp not in canonical_graph["timestamps"]:
                raise ValueError("condition C timestamp is not in the canonical graph")
            declared_communities = {
                community["communityId"] for community in canonical_graph["communities"]
                if community["timestamp"] == timestamp
            }
            canonical_membership = {
                node_id: community["communityId"]
                for community in canonical_graph["communities"] if community["timestamp"] == timestamp
                for node_id in community["nodeIds"]
            }
            if any(canonical_membership.get(node["id"]) != node.get("communityId") for node in nodes):
                raise ValueError("condition C displayed node membership differs from the canonical graph")
        else:
            declared_communities = {
                community["community_id"] for community in snapshot["communities"]
            }
        records.append({
            "timestamp": timestamp, "source_path": str(path.resolve()), "source_sha256": sha256_file(path),
            "metrics": measure_graph_readability(nodes, edges, transform, marker_diameter_px=diameter,
                                                 declared_community_ids=declared_communities),
        })
    return {
        "schema_version": "graph-readability/v1", "condition": condition, "dataset": dataset,
        "window": window, "mode": mode,
        "display": {"x_axis": asdict(transform.x_axis), "y_axis": asdict(transform.y_axis),
                    "viewport": asdict(transform.viewport), "marker_diameter_px": diameter,
                    "display_settings_path": str(display_settings_path.resolve()),
                    "display_settings_sha256": sha256_file(display_settings_path),
                    "axis_scope": "fixed-across-conditions"},
        "metric_source": "final Graph View node and edge geometry; not optimization-metrics CSV",
        "canonical_graph_path": str(canonical_graph_path.resolve()) if canonical_graph_path else None,
        "canonical_graph_sha256": sha256_file(canonical_graph_path) if canonical_graph_path else None,
        "snapshots": records,
    }


def write_readability_record(record: Mapping[str, Any], output_path: Path) -> None:
    """Write results to a new file while preserving existing artifacts."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8") as output_file:
        json.dump(record, output_file, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        output_file.write("\n")
