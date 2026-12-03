"""Pair the generated A and B layouts by representative window to compare temporal stability."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict
import json
from math import isfinite
from pathlib import Path
from statistics import median
from typing import Any, Mapping

from evaluation.analyses.result_jsonl import validate_comparison_row
from evaluation.analyses.temporal_diagnostics import measure_temporal_diagnostics
from evaluation.analyses.temporal_geometry import CommunityGeometry, GraphSnapshot, NodeGeometry, measure_temporal_geometry
from evaluation.common.display_coordinates import PixelViewport, common_window_transform
from evaluation.common.run_metadata import sha256_file
from evaluation.datasets.representative_windows import select_representative_windows
from evaluation.metrics.graph_readability import measure_graph_readability


class RunUnavailable(Exception):
    """Well-formed run whose results are missing or unusable because generation failed."""


def _object(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _number(value: Any, label: str) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _canonical_catalog(canonical_graph: Mapping[str, Any]) -> dict[int, dict[str, Mapping[str, Any]]]:
    catalog: dict[int, dict[str, Mapping[str, Any]]] = defaultdict(dict)
    for item in _array(canonical_graph.get("communities"), "canonical communities"):
        community = _object(item, "canonical community")
        timestamp = community.get("timestamp")
        if type(timestamp) is not int or timestamp < 0:
            raise ValueError("canonical community timestamp must be a nonnegative integer")
        community_id = _text(community.get("communityId"), "canonical communityId")
        _text(community.get("dynamicCommunityId"), "canonical dynamicCommunityId")
        node_ids = _array(community.get("nodeIds"), "canonical nodeIds")
        if not node_ids or any(not isinstance(node_id, str) or not node_id for node_id in node_ids):
            raise ValueError("canonical nodeIds must be nonempty strings")
        if community_id in catalog[timestamp]:
            raise ValueError("duplicate canonical community ID")
        catalog[timestamp][community_id] = community
    return catalog


def _edge_multiset(edges: list[Any]) -> Counter[tuple[str, str]]:
    pairs: Counter[tuple[str, str]] = Counter()
    for value in edges:
        edge = _object(value, "edge")
        source = _text(edge.get("source"), "edge source")
        target = _text(edge.get("target"), "edge target")
        pairs[tuple(sorted((source, target)))] += 1
    return pairs


def _graph_snapshot(snapshot: Mapping[str, Any], timestamp: int,
                    canonical: Mapping[str, Mapping[str, Any]], *, condition: str) -> GraphSnapshot:
    communities = {}
    declared_membership = {}
    for value in _array(snapshot.get("communities"), "layout communities"):
        community = _object(value, "layout community")
        community_id = _text(community.get("community_id"), "layout community_id")
        if community_id not in canonical or community_id in communities:
            raise ValueError("layout communities differ from canonical communities")
        node_ids = tuple(_text(node_id, "community node ID") for node_id in _array(community.get("node_ids"), "community node_ids"))
        if set(node_ids) != set(canonical[community_id]["nodeIds"]) or len(node_ids) != len(set(node_ids)):
            raise ValueError("layout community membership differs from canonical graph")
        dynamic_id = canonical[community_id]["dynamicCommunityId"]
        if condition == "B" and community.get("dynamic_community_id") != dynamic_id:
            raise ValueError("B community dynamic ID differs from canonical graph")
        if dynamic_id in communities:
            raise ValueError("duplicate dynamic community ID within a snapshot")
        communities[dynamic_id] = CommunityGeometry(
            community_id, node_ids, _number(community.get("x"), "community x"),
            _number(community.get("y"), "community y"),
        )
        for node_id in node_ids:
            if node_id in declared_membership:
                raise ValueError("node belongs to multiple communities")
            declared_membership[node_id] = (community_id, dynamic_id)
    if set(communities) != {item["dynamicCommunityId"] for item in canonical.values()}:
        raise ValueError("layout communities differ from canonical communities")
    nodes = {}
    for value in _array(snapshot.get("nodes"), "layout nodes"):
        node = _object(value, "layout node")
        node_id = _text(node.get("id"), "layout node ID")
        if node_id in nodes or node_id not in declared_membership:
            raise ValueError("layout node IDs differ from community membership")
        community_id, dynamic_id = declared_membership[node_id]
        if node.get("community_id") != community_id:
            raise ValueError("layout node community ID differs from canonical graph")
        if condition == "B" and node.get("dynamic_community_id") != dynamic_id:
            raise ValueError("B node dynamic ID differs from canonical graph")
        nodes[node_id] = NodeGeometry(community_id, dynamic_id, _number(node.get("x"), "node x"),
                                      _number(node.get("y"), "node y"))
    if set(nodes) != set(declared_membership):
        raise ValueError("layout node IDs differ from community membership")
    edges = _array(snapshot.get("edges"), "layout edges")
    edge_pairs = _edge_multiset(edges)
    if any(source not in nodes or target not in nodes for source, target in edge_pairs):
        raise ValueError("layout edge endpoint is not displayed")
    return GraphSnapshot(timestamp, nodes, communities,
                         tuple((edge["source"], edge["target"]) for edge in edges))


def _load_a_record(path: Path, timestamp: int, dataset: str,
                   canonical: Mapping[str, Mapping[str, Any]]) -> tuple[GraphSnapshot, Mapping[str, Any]]:
    record = _object(json.loads(path.read_text(encoding="utf-8")), "A record")
    if (record.get("schema_version") != "independent-layout/v2" or record.get("condition") != "A"
            or record.get("dataset") != dataset or type(record.get("timestamp")) is not int
            or record["timestamp"] != timestamp or record.get("window") is not None or record.get("mode") is not None):
        raise ValueError("A record identity or format differs from requested snapshot")
    if record.get("status") == "failed" and isinstance(record.get("missing_reason"), str) and record["missing_reason"]:
        raise RunUnavailable("a_run_failed")
    if record.get("status") != "success":
        raise ValueError("A record status or missing_reason is invalid")
    if record.get("missing_reason") is not None:
        raise ValueError("successful A record must not have a missing_reason")
    layout = _object(record.get("layout"), "A layout")
    return _graph_snapshot(layout, timestamp, canonical, condition="A"), record


def _load_b_record(path: Path, window: str, mode: str, dataset: str,
                   canonical_catalog: Mapping[int, Mapping[str, Mapping[str, Any]]]) -> tuple[dict[int, GraphSnapshot], set[str], Mapping[str, Any]]:
    record = _object(json.loads(path.read_text(encoding="utf-8")), "B record")
    if (record.get("schema_version") != "shared-window-layout/v1" or record.get("condition") != "B"
            or (record.get("dataset"), record.get("window"), record.get("mode")) != (dataset, window, mode)):
        raise ValueError("B record identity or format differs from requested window")
    if record.get("status") == "failed" and isinstance(record.get("missing_reason"), str) and record["missing_reason"]:
        raise RunUnavailable("b_run_failed")
    if record.get("status") != "success":
        raise ValueError("B record status or missing_reason is invalid")
    if record.get("missing_reason") is not None:
        raise ValueError("successful B record must not have a missing_reason")
    layout = _object(record.get("layout"), "B layout")
    if layout.get("transition_weight") != 0:
        raise ValueError("B transition weight must be zero")
    bone_ids = set()
    for value in _array(layout.get("communities"), "B Bone communities"):
        community = _object(value, "B Bone community")
        dynamic_id = _text(community.get("dynamic_community_id"), "B Bone dynamic ID")
        if dynamic_id in bone_ids:
            raise ValueError("duplicate B Bone dynamic ID")
        bone_ids.add(dynamic_id)
    known_dynamic_ids = {community["dynamicCommunityId"] for communities in canonical_catalog.values()
                         for community in communities.values()}
    if not bone_ids.issubset(known_dynamic_ids):
        raise ValueError("B Bone includes a noncanonical dynamic ID")
    snapshots = {}
    for value in _array(layout.get("snapshots"), "B snapshots"):
        snapshot = _object(value, "B snapshot")
        timestamp = snapshot.get("timestamp")
        if type(timestamp) is not int or timestamp not in canonical_catalog or timestamp in snapshots:
            raise ValueError("B snapshot timestamp is invalid or duplicate")
        snapshots[timestamp] = _graph_snapshot(snapshot, timestamp, canonical_catalog[timestamp], condition="B")
    return snapshots, bone_ids, record


def _check_comparable_optimizers(a_records: Mapping[int, Mapping[str, Any]], b_record: Mapping[str, Any]) -> None:
    """Keep differences in saved settings out of the primary A/B analysis."""

    b_settings = _object(b_record.get("optimizer"), "B optimizer")
    fields = ("iterations", "learning_rate", "weights", "boundary_learning_rate", "angular_delta", "adoption_rule")
    b_values = {field: b_settings.get(field) for field in fields}
    b_weights = _object(b_values["weights"], "B optimizer weights")
    if b_weights.get("transition") != 0:
        raise ValueError("B optimizer transition weight must be zero")
    for timestamp, record in a_records.items():
        optimizer = _object(record.get("optimizer"), f"A optimizer at {timestamp}")
        settings = _object(optimizer.get("structural_optimization"), f"A structural optimizer at {timestamp}")
        a_values = {field: settings.get(field) for field in fields}
        a_weights = _object(a_values["weights"], f"A optimizer weights at {timestamp}")
        if a_weights.get("transition") != 0 or a_values != b_values:
            raise ValueError("A/B structural optimizer settings differ")


def _metric_values(measurement: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    values = {}
    for name, metric in measurement["metrics"].items():
        values[name] = dict(metric)
        if "p90" in metric:
            values[f"{name}_p90"] = {
                "value": metric["p90"], "denominator": metric["denominator"],
                "missing_reason": metric["missing_reason"],
            }
    return values


def _readability_metrics(snapshot: GraphSnapshot, dynamic_ids: set[str], transform,
                         marker_diameter_px: float) -> dict[str, dict[str, Any]]:
    node_ids = {node_id for node_id, node in snapshot.nodes.items()
                if node.dynamic_community_id in dynamic_ids}
    nodes = [
        {"id": node_id, "community_id": snapshot.nodes[node_id].community_id,
         "x": snapshot.nodes[node_id].x, "y": snapshot.nodes[node_id].y}
        for node_id in sorted(node_ids)
    ]
    edges = [{"source": source, "target": target} for source, target in snapshot.edges
             if source in node_ids and target in node_ids]
    measured = measure_graph_readability(
        nodes, edges, transform, marker_diameter_px=marker_diameter_px,
        declared_community_ids={snapshot.communities[dynamic_id].community_id for dynamic_id in dynamic_ids},
    )
    return {
        "actual_crossing_rate": measured["actual_crossings"],
        "node_overlap_rate": measured["node_overlap"],
        "community_envelope_overlap_rate": measured["community_envelope_overlap"],
        "edge_length_median": {"value": measured["edge_length"]["median"],
                               "denominator": measured["edge_length"]["denominator"],
                               "missing_reason": measured["edge_length"]["missing_reason"]},
        "edge_length_p90": {"value": measured["edge_length"]["p90"],
                            "denominator": measured["edge_length"]["denominator"],
                            "missing_reason": measured["edge_length"]["missing_reason"]},
        "incident_edge_angle_p10_degrees": {"value": measured["incident_edge_angle"]["p10_degrees"],
                                            "denominator": measured["incident_edge_angle"]["denominator"],
                                            "missing_reason": measured["incident_edge_angle"]["missing_reason"]},
        "structural_stress": measured["structural_stress"],
    }


def _paired_differences(a_metrics: Mapping[str, Mapping[str, Any]],
                        b_metrics: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    if set(a_metrics) != set(b_metrics):
        raise ValueError("A/B metric names differ")
    differences = {}
    for name in sorted(a_metrics):
        a_value, b_value = a_metrics[name]["value"], b_metrics[name]["value"]
        differences[name] = {
            "value": a_value - b_value if a_value is not None and b_value is not None else None,
            "denominator": 1 if a_value is not None and b_value is not None else 0,
            "missing_reason": (None if a_value is not None and b_value is not None else
                               "both_missing" if a_value is None and b_value is None else
                               "a_missing" if a_value is None else "b_missing"),
        }
    return differences


def _participant_ids(event: Mapping[str, Any], catalog: Mapping[int, Mapping[str, Mapping[str, Any]]]
                     ) -> tuple[set[str], set[str]]:
    if event["eventType"] == "non_event_adjacent":
        return set(), set()
    source = catalog[event["sourceTimestamp"]]
    target = catalog[event["targetTimestamp"]]
    source_ids = set()
    target_ids = set()
    for community_id in _array(event.get("sourceCommunityIds"), "event sourceCommunityIds"):
        if community_id not in source:
            raise ValueError("event source participant is not canonical")
        source_ids.add(source[community_id]["dynamicCommunityId"])
    for community_id in _array(event.get("targetCommunityIds"), "event targetCommunityIds"):
        if community_id not in target:
            raise ValueError("event target participant is not canonical")
        target_ids.add(target[community_id]["dynamicCommunityId"])
    return source_ids, target_ids


def create_ab_pair_records(
    canonical_graph: Mapping[str, Any], window_manifest: Mapping[str, Any], *,
    dataset: str, a_paths: Mapping[int, Path], b_paths: Mapping[tuple[str, str], Path],
    viewport: PixelViewport, marker_diameter_px: float = 6.0,
    analysis_scope: str = "primary_event",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Pair A and B after generation and record event representative windows and their coverage."""

    if not dataset.strip():
        raise ValueError("dataset must be nonempty")
    if type(marker_diameter_px) not in (int, float) or not isfinite(marker_diameter_px) or marker_diameter_px <= 0:
        raise ValueError("marker_diameter_px must be finite and positive")
    if analysis_scope not in ("primary_event", "non_event_adjacent"):
        raise ValueError("unsupported analysis_scope")
    canonical_catalog = _canonical_catalog(canonical_graph)
    representative = select_representative_windows(canonical_graph, window_manifest)
    assignments = {item.event_group_id: item for item in representative.assignments}
    windows = {window["windowId"]: window for window in window_manifest["windows"]}
    modes = tuple(window_manifest["boneModes"])
    exclusion_reasons: Counter[str] = Counter()
    pair_records = []
    for event in canonical_graph["events"]:
        expected_types = ("split", "merge") if analysis_scope == "primary_event" else ("non_event_adjacent",)
        if event["eventType"] not in expected_types:
            continue
        assignment = assignments[event["eventGroupId"]]
        if assignment.window_id is None:
            exclusion_reasons[assignment.missing_reason or "representative_window_missing"] += len(modes)
            continue
        window = windows[assignment.window_id]
        source_timestamp, target_timestamp = event["sourceTimestamp"], event["targetTimestamp"]
        window_timestamps = tuple(window["timestamps"])
        if (source_timestamp not in window_timestamps or target_timestamp not in window_timestamps
                or window_timestamps.index(target_timestamp) != window_timestamps.index(source_timestamp) + 1):
            exclusion_reasons["nonadjacent_event_pair"] += len(modes)
            continue
        for mode in modes:
            b_key = (assignment.window_id, mode)
            if b_key not in b_paths:
                exclusion_reasons["b_record_missing"] += 1
                continue
            if any(timestamp not in a_paths for timestamp in window_timestamps):
                exclusion_reasons["a_record_missing"] += 1
                continue
            try:
                a_snapshots = {}
                a_records = {}
                for timestamp in window_timestamps:
                    a_snapshots[timestamp], a_records[timestamp] = _load_a_record(
                        a_paths[timestamp], timestamp, dataset, canonical_catalog[timestamp])
                b_snapshots, bone_ids, b_record = _load_b_record(
                    b_paths[b_key], assignment.window_id, mode, dataset, canonical_catalog)
            except RunUnavailable as error:
                exclusion_reasons[str(error)] += 1
                continue
            if set(b_snapshots) != set(window_timestamps):
                raise ValueError("B record snapshots differ from representative window")
            _check_comparable_optimizers(a_records, b_record)
            for timestamp in window_timestamps:
                a_snapshot, b_snapshot = a_snapshots[timestamp], b_snapshots[timestamp]
                if set(a_snapshot.nodes) != set(b_snapshot.nodes) or _edge_multiset([
                    {"source": source, "target": target} for source, target in a_snapshot.edges
                ]) != _edge_multiset([{"source": source, "target": target} for source, target in b_snapshot.edges]):
                    raise ValueError("A/B displayed node or edge sets differ")
            all_coordinates = [
                (node.x, node.y)
                for snapshot in (*a_snapshots.values(), *b_snapshots.values())
                for node in snapshot.nodes.values()
            ]
            transform = common_window_transform(all_coordinates, viewport)
            continuous_ids = (set(a_snapshots[source_timestamp].communities)
                              & set(a_snapshots[target_timestamp].communities)
                              & set(b_snapshots[source_timestamp].communities)
                              & set(b_snapshots[target_timestamp].communities))
            eligible_ids = continuous_ids & bone_ids
            source_participants, target_participants = _participant_ids(event, canonical_catalog)
            inherited_participants = source_participants & target_participants
            new_participants = target_participants - source_participants
            ended_participants = source_participants - target_participants
            condition_measurements = {}
            for condition, snapshots in (("A", a_snapshots), ("B", b_snapshots)):
                before, after = snapshots[source_timestamp], snapshots[target_timestamp]
                geometry = measure_temporal_geometry(before, after, eligible_ids, transform)
                diagnostic = measure_temporal_diagnostics(
                    before, after, eligible_ids, set(geometry["details"]["invariant_dynamic_community_ids"]), transform)
                readability = {}
                for label, graph_snapshot in (("source", before), ("target", after)):
                    for scope, ids in (("bone", eligible_ids), ("full", set(graph_snapshot.communities))):
                        readability.update({
                            f"{label}_{scope}_{name}": value
                            for name, value in _readability_metrics(
                                graph_snapshot, ids, transform, marker_diameter_px).items()
                        })
                inherited_geometry = measure_temporal_geometry(
                    before, after, inherited_participants & eligible_ids, transform)
                participant_metric = dict(inherited_geometry["metrics"]["community_centroid_movement"])
                condition_measurements[condition] = {
                    "metrics": {**_metric_values(geometry), **_metric_values(diagnostic), **readability,
                                "inherited_participant_centroid_movement": participant_metric},
                    "details": {"geometry": geometry["details"], "diagnostics": {
                        "settings": diagnostic["settings"],
                        "anchor_dynamic_community_ids": diagnostic["anchor_dynamic_community_ids"],
                        "reflection_improves_residual": diagnostic["reflection_improves_residual"],
                    }},
                }
            a_source_hashes = {str(timestamp): sha256_file(a_paths[timestamp]) for timestamp in window_timestamps}
            a_seeds = {str(timestamp): record.get("seed") for timestamp, record in a_records.items()}
            b_seed = b_record.get("fallback_seed")
            if any(type(seed) is not int for seed in a_seeds.values()) or type(b_seed) is not int:
                raise ValueError("A/B seeds must be integers")
            a_commits = [record.get("commit") for record in a_records.values()]
            if any(not isinstance(value, str) or not value.strip() for value in a_commits) or len(set(a_commits)) != 1:
                raise ValueError("A records in a window must have one nonempty commit")
            condition_measurements["A"].update({
                "seed": a_seeds[str(source_timestamp)], "seed_by_timestamp": a_seeds,
                "commit": a_commits[0],
                "source_sha256": sha256_file(a_paths[source_timestamp]),
                "source_hashes_by_timestamp": a_source_hashes,
            })
            condition_measurements["B"].update({
                "seed": b_seed, "commit": _text(b_record.get("commit"), "B commit"),
                "source_sha256": sha256_file(b_paths[b_key]),
            })
            row = {
                "schema_version": "comparison-pair/v1", "analysis_scope": analysis_scope, "dataset": dataset,
                "window": assignment.window_id, "mode": mode,
                "event_group_id": event["eventGroupId"], "event_type": event["eventType"],
                "source_timestamp": source_timestamp, "target_timestamp": target_timestamp,
                "conditions": condition_measurements,
                "paired_differences": _paired_differences(condition_measurements["A"]["metrics"],
                                                          condition_measurements["B"]["metrics"]),
                "coverage": {
                    "eligible_dynamic_community_ids": sorted(eligible_ids),
                    "eligible_dynamic_community_count": len(eligible_ids),
                    "continuous_dynamic_community_count": len(continuous_ids),
                    "bone_dynamic_community_count": len(bone_ids),
                    "bone_coverage_of_continuous": len(eligible_ids) / len(continuous_ids) if continuous_ids else None,
                    "excluded_bone_outside_dynamic_ids": sorted(continuous_ids - bone_ids),
                    "inherited_participant_dynamic_ids": sorted(inherited_participants),
                    "inherited_participant_eligible_count": len(inherited_participants & eligible_ids),
                    "new_participant_dynamic_ids": sorted(new_participants),
                    "new_participant_movement_missing_reason": "no_prior_dynamic_id" if new_participants else None,
                    "ended_participant_dynamic_ids": sorted(ended_participants),
                },
                "display": {"x_axis": asdict(transform.x_axis), "y_axis": asdict(transform.y_axis),
                            "viewport": asdict(transform.viewport), "marker_diameter_px": marker_diameter_px,
                            "axis_scope": "window-fixed-across-A-B"},
            }
            validate_comparison_row(row)
            pair_records.append(row)
    expected_types = ("split", "merge") if analysis_scope == "primary_event" else ("non_event_adjacent",)
    scoped_event_ids = {event["eventGroupId"] for event in canonical_graph["events"]
                        if event["eventType"] in expected_types}
    scoped_assignments = [assignment for assignment in representative.assignments
                          if assignment.event_group_id in scoped_event_ids]
    coverage = {
        "total_canonical_events": len(scoped_assignments),
        "selected_representative_events": sum(assignment.window_id is not None
                                               for assignment in scoped_assignments),
        "excluded_duplicate_window_occurrences": sum(
            assignment.occurrences_in_windows - 1 for assignment in scoped_assignments
            if assignment.window_id is not None),
        "representative_missing_reasons": dict(Counter(
            assignment.missing_reason for assignment in scoped_assignments
            if assignment.missing_reason is not None)),
        "comparison_exclusions": dict(sorted(exclusion_reasons.items())),
        "analyzed_event_mode_pairs": len(pair_records),
        "pairs_without_eligible_communities": sum(not row["coverage"]["eligible_dynamic_community_count"] for row in pair_records),
    }
    return pair_records, coverage


def create_non_event_adjacent_records(
    canonical_graph: Mapping[str, Any], window_manifest: Mapping[str, Any], *,
    dataset: str, a_paths: Mapping[int, Path], b_paths: Mapping[tuple[str, str], Path],
    viewport: PixelViewport, marker_diameter_px: float = 6.0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Secondary analysis of consecutive snapshots without events selected by the representative window rule."""

    timestamps = tuple(canonical_graph["timestamps"])
    event_pairs = {(event["sourceTimestamp"], event["targetTimestamp"]) for event in canonical_graph["events"]}
    existing_ids = {event["eventGroupId"] for event in canonical_graph["events"]}
    auxiliary_events = []
    for source, target in zip(timestamps, timestamps[1:]):
        if (source, target) in event_pairs:
            continue
        event_id = f"__non_event_adjacent__:{source}:{target}"
        if event_id in existing_ids:
            raise ValueError("synthetic non-event pair ID conflicts with canonical event")
        auxiliary_events.append({"eventGroupId": event_id, "eventType": "non_event_adjacent",
                                 "sourceTimestamp": source, "targetTimestamp": target})
    auxiliary_graph = {**canonical_graph, "events": [*canonical_graph["events"], *auxiliary_events]}
    auxiliary_windows = []
    for window in window_manifest["windows"]:
        window_timestamps = set(window["timestamps"])
        added_ids = [event["eventGroupId"] for event in auxiliary_events
                     if event["sourceTimestamp"] in window_timestamps and event["targetTimestamp"] in window_timestamps]
        auxiliary_windows.append({**window, "containedEventGroupIds": [*window["containedEventGroupIds"], *added_ids]})
    auxiliary_manifest = {**window_manifest, "windows": auxiliary_windows}
    return create_ab_pair_records(
        auxiliary_graph, auxiliary_manifest, dataset=dataset, a_paths=a_paths, b_paths=b_paths,
        viewport=viewport, marker_diameter_px=marker_diameter_px, analysis_scope="non_event_adjacent",
    )


def summarize_comparison_records(records: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize validated A minus B differences by dataset and mode and retain the worst examples."""

    groups: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    seen = set()
    for value in records:
        row = validate_comparison_row(value)
        if set(row["conditions"]) != {"A", "B"}:
            raise ValueError("A/B summary requires exactly conditions A and B")
        key = (row["dataset"], row["mode"], row["event_group_id"])
        if key in seen:
            raise ValueError("same eventGroupId appears more than once in a dataset/mode summary")
        seen.add(key)
        groups[(row["dataset"], row["mode"])].append(row)
    summaries = []
    for (dataset, mode), rows in sorted(groups.items()):
        metric_names = sorted(rows[0]["paired_differences"])
        metrics = {}
        for name in metric_names:
            observed = [(row["paired_differences"][name]["value"], row) for row in rows
                        if row["paired_differences"][name]["value"] is not None]
            differences = [value for value, _ in observed]
            direction = ("higher" if "incident_edge_angle" in name else
                         "descriptive" if "edge_length" in name else "lower")
            favorable = (lambda difference: difference < 0) if direction == "higher" else (
                lambda difference: difference > 0)
            unfavorable = (lambda difference: difference > 0) if direction == "higher" else (
                lambda difference: difference < 0)
            worst = (sorted(observed, key=lambda item: (-item[0], item[1]["event_group_id"]))
                     if direction == "higher" else
                     sorted(observed, key=lambda item: (item[0], item[1]["event_group_id"])))
            metrics[name] = {
                "median_a_minus_b": median(differences) if differences else None,
                "denominator": len(differences),
                "missing_reason": None if differences else "no_paired_values",
                "preferred_direction": direction,
                "improved_count": sum(favorable(value) for value in differences) if direction != "descriptive" else None,
                "worsened_count": sum(unfavorable(value) for value in differences) if direction != "descriptive" else None,
                "unchanged_count": sum(value == 0 for value in differences) if direction != "descriptive" else None,
                "worst_examples": [
                    {"event_group_id": row["event_group_id"], "window": row["window"], "a_minus_b": value}
                    for value, row in worst[:3]
                ] if direction != "descriptive" else [],
            }
        summaries.append({"dataset": dataset, "mode": mode, "event_count": len(rows), "metrics": metrics})
    return {"schema_version": "ab-temporal-summary/v1", "by_dataset_mode": summaries}
