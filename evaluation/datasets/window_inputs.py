"""Read original snapshots and standard window outputs for evaluation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping

from dashboard_pipeline.pipeline.canonical_transition_io import (
    CanonicalTransitionValidationContext,
    load_window_manifest,
)


@dataclass(frozen=True)
class Snapshot:
    """Original inputs for one timestamp, independent of windows and the Bone."""

    timestamp: int
    communities: Mapping[str, tuple[str, ...]]
    edges: tuple[tuple[str, str], ...]
    node_ids: tuple[str, ...]


@dataclass(frozen=True)
class WeightedCommunityEdge:
    source: str
    target: str
    weight: int


@dataclass(frozen=True)
class WindowInputs:
    """Read-only input for one window and mode in conditions B and C."""

    window_id: str
    mode: str
    timestamps: tuple[int, ...]
    event_group_ids: tuple[str, ...]
    snapshots: Mapping[int, Snapshot]
    canonical_graph: Mapping[str, Any]
    projections: Mapping[int, Mapping[str, Any]]
    bone_coordinates: Mapping[str, tuple[float, float]]
    bone_layout_weights: Mapping[str, float]
    structural_edges: tuple[WeightedCommunityEdge, ...]
    transition_edges: tuple[WeightedCommunityEdge, ...]


def load_snapshot(input_directory: Path, timestamp: int) -> Snapshot:
    """Read one snapshot from its two timestamped input files."""

    if type(timestamp) is not int or timestamp < 0:
        raise ValueError("timestampは非負の整数である必要があります")
    community_path = input_directory / f"communities-{timestamp}.txt"
    graph_path = input_directory / f"graph-{timestamp}.txt"
    communities: dict[str, tuple[str, ...]] = {}
    owner_by_node: dict[str, str] = {}
    for line_number, raw_line in enumerate(community_path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw_line.strip():
            continue
        community_id, separator, raw_members = raw_line.partition("\t")
        community_id = community_id.strip()
        if not separator or not community_id or community_id in communities:
            raise ValueError(f"{community_path}:{line_number}: community IDが不正または重複しています")
        members_text = raw_members.strip()
        if not members_text.startswith("[") or not members_text.endswith("]"):
            raise ValueError(f"{community_path}:{line_number}: node一覧が不正です")
        members = [token.strip().strip('"\'') for token in members_text[1:-1].split(",") if token.strip()]
        if not members:
            raise ValueError(f"{community_path}:{line_number}: 空でないnode配列が必要です")
        if any(not node.strip() for node in members):
            raise ValueError(f"{community_path}:{line_number}: node IDが不正です")
        for node_id in members:
            if node_id in owner_by_node:
                raise ValueError(f"{community_path}:{line_number}: node {node_id!r}の所属が重複しています")
            owner_by_node[node_id] = community_id
        communities[community_id] = tuple(sorted(members))

    edges: list[tuple[str, str]] = []
    all_node_ids = set(owner_by_node)
    for line_number, raw_line in enumerate(graph_path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw_line.strip():
            continue
        fields = re.split(r"[\t\s,]+", raw_line.strip())
        if len(fields) < 2:
            raise ValueError(f"{graph_path}:{line_number}: edgeの両端が必要です")
        source, target = (field.strip('"\'') for field in fields[:2])
        if not source or not target:
            raise ValueError(f"{graph_path}:{line_number}: edge endpointが空です")
        edges.append((source, target))
        all_node_ids.update((source, target))
    return Snapshot(timestamp, communities, tuple(edges), tuple(sorted(all_node_ids)))


def load_window_inputs(input_directory: Path, layout_root: Path, window_id: str, mode: str) -> WindowInputs:
    """Match original snapshots to the validated canonical graph and manifest for B and C."""

    context = CanonicalTransitionValidationContext.load(layout_root)
    canonical_graph = context.canonical_graph
    manifest = load_window_manifest(layout_root, canonical_graph)
    matching_windows = [window for window in manifest["windows"] if window["windowId"] == window_id]
    if not matching_windows:
        raise ValueError(f"windowがありません: {window_id}")
    if mode not in manifest["boneModes"]:
        raise ValueError(f"bone modeがありません: {mode}")
    window = matching_windows[0]
    timestamps = tuple(window["timestamps"])
    snapshots = {timestamp: load_snapshot(input_directory, timestamp) for timestamp in timestamps}
    for timestamp, snapshot in snapshots.items():
        canonical_members = {
            community["communityId"]: tuple(sorted(community["nodeIds"]))
            for community in canonical_graph["communities"]
            if community["timestamp"] == timestamp
        }
        if snapshot.communities != canonical_members:
            raise ValueError(f"timestamp {timestamp}: 元snapshotとcanonical communityのmembershipが一致しません")

    graph_layout_directory = layout_root / window["layoutPaths"][mode]
    graph_layouts_by_timestamp = context.load_graph_layouts(graph_layout_directory, timestamps)
    for timestamp, snapshot in snapshots.items():
        projection = graph_layouts_by_timestamp[timestamp]
        if {node["id"] for node in projection["nodes"]} != set(snapshot.node_ids):
            raise ValueError(f"timestamp {timestamp}: 元snapshotとGraph Layoutのnode集合が一致しません")
        original_edges = Counter(_unordered_pair(*edge) for edge in snapshot.edges)
        projected_edges = Counter(_unordered_pair(link["source"], link["target"]) for link in projection["links"])
        if original_edges != projected_edges:
            raise ValueError(f"timestamp {timestamp}: 元snapshotとGraph Layoutのedge集合が一致しません")

    global_before_path = graph_layout_directory / "graph-global-before.json"
    global_before = json.loads(global_before_path.read_text(encoding="utf-8"))
    if not isinstance(global_before, dict) or not isinstance(global_before.get("nodes"), list):
        raise ValueError(f"{global_before_path}: Global Layoutのnodesが不正です")
    bone_coordinates: dict[str, tuple[float, float]] = {}
    bone_layout_weights: dict[str, float] = {}
    for raw_node in global_before["nodes"]:
        if not isinstance(raw_node, dict) or not isinstance(raw_node.get("id"), str):
            raise ValueError(f"{global_before_path}: Bone node IDが不正です")
        node_id = raw_node["id"]
        if not node_id or node_id in bone_coordinates or raw_node.get("metanodeId") != node_id:
            raise ValueError(f"{global_before_path}: Bone node IDが不正または重複しています")
        values = (raw_node.get("x"), raw_node.get("y"), raw_node.get("layoutWeight"))
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
            raise ValueError(f"{global_before_path}: Bone座標またはweightが不正です")
        bone_coordinates[node_id] = (float(values[0]), float(values[1]))
        bone_layout_weights[node_id] = float(values[2])
    dynamic_ids = {
        community["dynamicCommunityId"]
        for community in canonical_graph["communities"]
        if community["timestamp"] in timestamps
    }
    if not set(bone_coordinates).issubset(dynamic_ids):
        raise ValueError(f"{global_before_path}: windowにないdynamic communityがBoneに含まれます")

    dynamic_id_by_community = {
        (community["timestamp"], community["communityId"]): community["dynamicCommunityId"]
        for community in canonical_graph["communities"]
        if community["timestamp"] in timestamps
    }
    structural_weights: Counter[tuple[str, str]] = Counter()
    for timestamp, snapshot in snapshots.items():
        community_by_node = {
            node_id: dynamic_id_by_community[(timestamp, community_id)]
            for community_id, node_ids in snapshot.communities.items()
            for node_id in node_ids
        }
        for source, target in snapshot.edges:
            source_id = community_by_node.get(source)
            target_id = community_by_node.get(target)
            if source_id and target_id and source_id != target_id and source_id in bone_coordinates and target_id in bone_coordinates:
                structural_weights[_unordered_pair(source_id, target_id)] += 1
    transition_weights: Counter[tuple[str, str]] = Counter()
    timestamp_set = set(timestamps)
    for transition in canonical_graph["transitions"]:
        source_timestamp = transition["sourceTimestamp"]
        target_timestamp = transition["targetTimestamp"]
        if source_timestamp not in timestamp_set or target_timestamp not in timestamp_set:
            continue
        source_id = dynamic_id_by_community[(source_timestamp, transition["sourceCommunityId"])]
        target_id = dynamic_id_by_community[(target_timestamp, transition["targetCommunityId"])]
        if source_id != target_id and source_id in bone_coordinates and target_id in bone_coordinates:
            transition_weights[_unordered_pair(source_id, target_id)] += transition["overlapCount"]

    _check_debug_edges(global_before, "structural_links", structural_weights, global_before_path)
    _check_debug_edges(global_before, "transition_links", transition_weights, global_before_path)
    return WindowInputs(
        window_id=window_id,
        mode=mode,
        timestamps=timestamps,
        event_group_ids=tuple(window["containedEventGroupIds"]),
        snapshots=snapshots,
        canonical_graph=canonical_graph,
        projections=graph_layouts_by_timestamp,
        bone_coordinates=bone_coordinates,
        bone_layout_weights=bone_layout_weights,
        structural_edges=_weighted_edges(structural_weights),
        transition_edges=_weighted_edges(transition_weights),
    )


def _unordered_pair(source: str, target: str) -> tuple[str, str]:
    return (source, target) if source <= target else (target, source)


def _weighted_edges(weights: Counter[tuple[str, str]]) -> tuple[WeightedCommunityEdge, ...]:
    return tuple(WeightedCommunityEdge(*pair, weight) for pair, weight in sorted(weights.items()))


def _check_debug_edges(
    global_before: dict[str, Any],
    field: str,
    expected_weights: Counter[tuple[str, str]],
    path: Path,
) -> None:
    links = global_before.get(field)
    if not isinstance(links, list):
        raise ValueError(f"{path}: {field}が配列ではありません")
    actual_pairs = []
    for link in links:
        if not isinstance(link, dict) or not isinstance(link.get("source"), str) or not isinstance(link.get("target"), str):
            raise ValueError(f"{path}: {field}のedgeが不正です")
        actual_pairs.append(_unordered_pair(link["source"], link["target"]))
    if Counter(actual_pairs) != Counter(expected_weights.keys()):
        raise ValueError(f"{path}: {field}が元snapshot・canonical transitionから得たBone edgeと一致しません")
