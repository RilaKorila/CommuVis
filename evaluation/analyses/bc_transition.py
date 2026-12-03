"""Compare the effects of transitions in B and C in the same coordinate system."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from dataclasses import asdict
from math import dist, hypot, isfinite
from pathlib import Path
from statistics import mean, median
from typing import Any, Mapping

from evaluation.analyses.result_jsonl import validate_comparison_row
from evaluation.analyses.bc_graph import GRAPH_FIELDS, measure_graph_views
from evaluation.common.display_coordinates import DisplayCoordinateTransform
from evaluation.common.run_metadata import sha256_file
from evaluation.datasets.representative_windows import select_representative_windows
from evaluation.metrics.run import load_display_settings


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


def _point(item: Mapping[str, Any], label: str) -> tuple[float, float]:
    point = (item.get("x"), item.get("y"))
    if any(type(value) not in (int, float) or not isfinite(value) for value in point):
        raise ValueError(f"{label} coordinates must be finite")
    return float(point[0]), float(point[1])


def _metric(value: float | None, denominator: int, reason: str | None = None) -> dict[str, Any]:
    if value is None:
        return {"value": None, "denominator": 0, "missing_reason": reason or "not_available"}
    return {"value": value, "denominator": denominator, "missing_reason": None}


def _pair(value_b: Mapping[str, Any], value_c: Mapping[str, Any]) -> dict[str, Any]:
    left, right = value_b["value"], value_c["value"]
    return _metric(left - right, 1) if left is not None and right is not None else _metric(
        None, 0, "both_missing" if left is None and right is None else "b_missing" if left is None else "c_missing")


def _catalog(canonical_graph: Mapping[str, Any]) -> dict[tuple[int, str], str]:
    result: dict[tuple[int, str], str] = {}
    for value in _array(canonical_graph.get("communities"), "canonical communities"):
        item = _object(value, "canonical community")
        timestamp = item.get("timestamp")
        if type(timestamp) is not int or timestamp < 0:
            raise ValueError("canonical community timestamp must be a nonnegative integer")
        key = (timestamp, _text(item.get("communityId"), "canonical communityId"))
        dynamic_id = _text(item.get("dynamicCommunityId"), "canonical dynamicCommunityId")
        if key in result:
            raise ValueError("duplicate canonical community")
        result[key] = dynamic_id
    return result


def _load_b(path: Path, dataset: str, window: str, mode: str) -> tuple[Mapping[str, Any], dict[str, tuple[float, float]], Counter[tuple[str, str]]]:
    record = _object(json.loads(path.read_text(encoding="utf-8")), "B record")
    if (record.get("schema_version"), record.get("condition"), record.get("status")) != (
            "shared-window-layout/v1", "B", "success"):
        raise ValueError("successful B record required")
    if (record.get("dataset"), record.get("window"), record.get("mode")) != (dataset, window, mode):
        raise ValueError("B record identity differs from requested comparison")
    layout = _object(record.get("layout"), "B layout")
    if layout.get("transition_weight") != 0:
        raise ValueError("B transition weight must be zero")
    coordinates: dict[str, tuple[float, float]] = {}
    for value in _array(layout.get("communities"), "B communities"):
        item = _object(value, "B community")
        dynamic_id = _text(item.get("dynamic_community_id"), "B dynamic community ID")
        if dynamic_id in coordinates:
            raise ValueError("duplicate B dynamic community ID")
        coordinates[dynamic_id] = _point(item, "B community")
    edges: Counter[tuple[str, str]] = Counter()
    for value in _array(layout.get("transition_edges"), "B transition edges"):
        item = _object(value, "B transition edge")
        source, target = _text(item.get("source"), "B transition source"), _text(item.get("target"), "B transition target")
        weight = item.get("weight")
        if source == target or type(weight) is not int or weight <= 0:
            raise ValueError("B transition edge is invalid")
        pair = tuple(sorted((source, target)))
        if pair in edges:
            raise ValueError("duplicate B transition edge")
        edges[pair] = weight
    return record, coordinates, edges


def _check_canonical_sources(b_record: Mapping[str, Any], canonical_graph: Mapping[str, Any],
                             window_manifest: Mapping[str, Any]) -> None:
    root = Path(_text(b_record.get("source_artifact"), "B source artifact root"))
    hashes = _object(b_record.get("input_hashes"), "B input hashes")
    for filename, expected in (("community-transition-graph.json", canonical_graph),
                               ("window-manifest.json", window_manifest)):
        path = root / filename
        if hashes.get(filename) != sha256_file(path) or json.loads(path.read_text(encoding="utf-8")) != expected:
            raise ValueError(f"B {filename} no longer matches canonical analysis input")


def _load_c(path: Path, dataset: str, window: str, mode: str) -> tuple[Mapping[str, Any], dict[str, tuple[float, float]]]:
    record = _object(json.loads(path.read_text(encoding="utf-8")), "C verification record")
    if (record.get("condition"), record.get("dataset"), record.get("window"), record.get("mode")) != ("C", dataset, window, mode):
        raise ValueError("C verification identity differs from requested comparison")
    scope = record.get("analysis_scope")
    if scope not in ("global_only", "global_and_graph"):
        raise ValueError("C Global Layout has not been verified against the normal artifact")
    verification = _object(record.get("verification"), "C verification")
    convergence = _object(record.get("convergence"), "C convergence")
    if (verification.get("global_coordinates_match") is not True
            or verification.get("metrics_match") is not True
            or convergence.get("adoption_matches") is not True
            or convergence.get("b_diagnostic_replay_matches_saved_final") is not True):
        raise ValueError("C Global Layout has not been verified against the normal artifact")
    if scope == "global_and_graph" and record.get("status") != "verified":
        raise ValueError("C Graph View verification status is inconsistent")
    artifacts = _object(record.get("normal_artifacts"), "C normal artifacts")
    final_path = Path(_text(artifacts.get("final_global"), "C final global path"))
    payload = _object(json.loads(final_path.read_text(encoding="utf-8")), "C final global artifact")
    coordinates: dict[str, tuple[float, float]] = {}
    for value in _array(payload.get("nodes"), "C Global Layout nodes"):
        item = _object(value, "C Global Layout node")
        dynamic_id = _text(item.get("id"), "C dynamic community ID")
        if dynamic_id in coordinates or item.get("metanodeId") != dynamic_id:
            raise ValueError("duplicate or invalid C dynamic community ID")
        coordinates[dynamic_id] = _point(item, "C Global Layout node")
    return record, coordinates


def _rank(target_distance: float, candidate_distances: list[float]) -> float | None:
    if not candidate_distances:
        return None
    less = sum(value < target_distance for value in candidate_distances)
    equal = sum(value == target_distance for value in candidate_distances)
    return less + (equal + 1) / 2


def _measure(
    coordinates: Mapping[str, tuple[float, float]], transition_pairs: list[tuple[str, str, int]],
    source_candidates: set[str], target_candidates: set[str],
    source_participants: set[str], target_participants: set[str],
    edge_weights: Mapping[tuple[str, str], int], display_transform: DisplayCoordinateTransform,
) -> dict[str, dict[str, Any]]:
    """Measure matching rank and separation in both directions against candidates at the opposite timestamp."""

    viewport = display_transform.viewport
    diagonal = hypot(viewport.width, viewport.height)
    def display_distance(source: str, target: str) -> float:
        return dist(display_transform.to_pixel(*coordinates[source]),
                    display_transform.to_pixel(*coordinates[target])) / diagonal

    distances = [display_distance(source, target)
                 for source, target, _ in transition_pairs]
    ranks: list[float] = []
    reciprocal_ranks: list[float] = []
    margins: list[float] = []
    participants_complete = (source_participants <= source_candidates and target_participants <= target_candidates)
    if participants_complete:
        for anchors, true_targets, candidates in (
            (source_participants, target_participants, target_candidates),
            (target_participants, source_participants, source_candidates),
        ):
            for anchor in anchors:
                candidate_ids = candidates & coordinates.keys()
                if not candidate_ids or not true_targets:
                    continue
                candidate_distances = {candidate: display_distance(anchor, candidate)
                                       for candidate in candidate_ids}
                for target in true_targets:
                    rank = _rank(candidate_distances[target], list(candidate_distances.values()))
                    if rank is not None:
                        ranks.append(rank)
                        reciprocal_ranks.append(1 / rank)
                nonparticipants = candidate_ids - true_targets
                if nonparticipants:
                    margins.append(min(candidate_distances[candidate] for candidate in nonparticipants)
                                   - max(candidate_distances[target] for target in true_targets))
    weighted_distances = [weight * dist(coordinates[pair[0]], coordinates[pair[1]])
                          for pair, weight in edge_weights.items()]
    return {
        "participant_distance_median": _metric(median(distances) if distances else None, len(distances),
                                                "no_covered_transition_pair"),
        "participant_distance_max": _metric(max(distances) if distances else None, len(distances),
                                             "no_covered_transition_pair"),
        "correspondence_rank": _metric(mean(ranks) if ranks else None, len(ranks),
                                       "true_participant_outside_bone" if not participants_complete else "no_rank_candidate"),
        "correspondence_reciprocal_rank": _metric(mean(reciprocal_ranks) if reciprocal_ranks else None,
                                                  len(reciprocal_ranks),
                                                  "true_participant_outside_bone" if not participants_complete else "no_rank_candidate"),
        "nonparticipant_separation_margin": _metric(mean(margins) if margins else None, len(margins),
                                                    "true_participant_outside_bone" if not participants_complete
                                                    else "no_nonparticipant_candidate"),
        # Kotlin's transition_displacement is sum(weight * raw distance) / unique MetaEdge count.
        "weighted_pair_distance": _metric(mean(weighted_distances) if weighted_distances else None,
                                           len(weighted_distances), "no_weighted_bone_transition_edge"),
    }


def create_bc_pair_records(canonical_graph: Mapping[str, Any], window_manifest: Mapping[str, Any], *, dataset: str,
                           b_paths: Mapping[tuple[str, str], Path], c_paths: Mapping[tuple[str, str], Path],
                           display_settings_path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Record Bone coverage of canonical transitions and paired B/C values for each representative window."""

    catalog = _catalog(canonical_graph)
    display_transform, marker_diameter_px = load_display_settings(display_settings_path)
    transition_by_id = {_text(item.get("transitionId"), "transition ID"): _object(item, "canonical transition")
                        for item in _array(canonical_graph.get("transitions"), "canonical transitions")}
    if len(transition_by_id) != len(canonical_graph["transitions"]):
        raise ValueError("duplicate canonical transition ID")
    assignments = {item.event_group_id: item for item in select_representative_windows(canonical_graph, window_manifest).assignments}
    modes = tuple(_array(window_manifest.get("boneModes"), "bone modes"))
    exclusions: Counter[str] = Counter()
    event_ids_by_pair: dict[tuple[str, str], set[str]] = defaultdict(set)
    for event_value in canonical_graph["events"]:
        event = _object(event_value, "canonical event")
        for transition_id in event.get("transitionIds", []):
            transition = transition_by_id[transition_id]
            source = catalog[(transition["sourceTimestamp"], transition["sourceCommunityId"])]
            target = catalog[(transition["targetTimestamp"], transition["targetCommunityId"])]
            if source != target:
                event_ids_by_pair[tuple(sorted((source, target)))].add(event["eventGroupId"])
    records = []
    for event_value in _array(canonical_graph.get("events"), "canonical events"):
        event = _object(event_value, "canonical event")
        if event.get("eventType") not in ("split", "merge"):
            continue
        event_id = _text(event.get("eventGroupId"), "event group ID")
        assignment = assignments[event_id]
        if assignment.window_id is None:
            exclusions[assignment.missing_reason or "representative_window_missing"] += len(modes)
            continue
        source_timestamp, target_timestamp = event.get("sourceTimestamp"), event.get("targetTimestamp")
        if type(source_timestamp) is not int or type(target_timestamp) is not int or target_timestamp <= source_timestamp:
            raise ValueError("event timestamps are invalid")
        transition_ids = [_text(value, "event transition ID") for value in _array(event.get("transitionIds"), "event transition IDs")]
        for mode in modes:
            key = (assignment.window_id, mode)
            if key not in b_paths or key not in c_paths:
                exclusions["b_or_c_record_missing"] += 1
                continue
            b_record, b_coordinates, edge_weights = _load_b(b_paths[key], dataset, assignment.window_id, mode)
            _check_canonical_sources(b_record, canonical_graph, window_manifest)
            c_record, c_coordinates = _load_c(c_paths[key], dataset, assignment.window_id, mode)
            if set(b_coordinates) != set(c_coordinates):
                raise ValueError("B and C Global Layout Bone IDs differ")
            if c_record.get("b_record_sha256") != sha256_file(b_paths[key]):
                raise ValueError("C verification belongs to a different B record")
            if c_record.get("normal_artifact_root") != b_record.get("source_artifact"):
                raise ValueError("B and C normal artifact roots differ")
            c_artifacts = _object(c_record["normal_artifacts"], "C normal artifacts")
            c_final_path = Path(c_artifacts["final_global"])
            if c_artifacts.get("final_global_sha256") != sha256_file(c_final_path):
                raise ValueError("normal C final artifact changed after verification")
            bone_ids = set(b_coordinates)
            viewport = display_transform.viewport
            source_candidates = {dynamic_id for (timestamp, _), dynamic_id in catalog.items()
                                 if timestamp == source_timestamp} & bone_ids
            target_candidates = {dynamic_id for (timestamp, _), dynamic_id in catalog.items()
                                 if timestamp == target_timestamp} & bone_ids
            source_participants = {catalog[(source_timestamp, community_id)] for community_id in event["sourceCommunityIds"]}
            target_participants = {catalog[(target_timestamp, community_id)] for community_id in event["targetCommunityIds"]}
            candidate_pairs: list[tuple[str, str, int]] = []
            all_bone_pairs: list[tuple[str, str, int]] = []
            event_local_pairs = []
            same_dynamic_count = 0
            missing_bone_edge_count = 0
            transition_mappings = []
            for transition_id in transition_ids:
                transition = transition_by_id.get(transition_id)
                if transition is None:
                    raise ValueError("event references unknown canonical transition")
                event_local_pairs.append({"source_community_id": transition["sourceCommunityId"],
                                          "target_community_id": transition["targetCommunityId"]})
                source = catalog[(transition["sourceTimestamp"], transition["sourceCommunityId"])]
                target = catalog[(transition["targetTimestamp"], transition["targetCommunityId"])]
                if source == target:
                    same_dynamic_count += 1
                    transition_mappings.append({"transition_id": transition_id, "dynamic_pair": [source, target],
                                                "overlap_count": transition["overlapCount"],
                                                "status": "same_dynamic_id", "shared_event_count": 0})
                    continue
                pair = tuple(sorted((source, target)))
                if source not in bone_ids or target not in bone_ids:
                    missing_bone_edge_count += 1
                    status = "bone_endpoint_missing"
                else:
                    all_bone_pairs.append((source, target, transition["overlapCount"]))
                    if pair not in edge_weights:
                        missing_bone_edge_count += 1
                        status = "bone_transition_edge_missing"
                    else:
                        status = "covered"
                        candidate_pairs.append((source, target, transition["overlapCount"]))
                transition_mappings.append({"transition_id": transition_id, "dynamic_pair": list(pair),
                                            "overlap_count": transition["overlapCount"], "status": status,
                                            "shared_event_count": len(event_ids_by_pair[pair]),
                                            "bone_edge_weight": edge_weights.get(pair)})
            b_metrics = _measure(b_coordinates, candidate_pairs, source_candidates, target_candidates,
                                 source_participants, target_participants, edge_weights, display_transform)
            c_metrics = _measure(c_coordinates, candidate_pairs, source_candidates, target_candidates,
                                 source_participants, target_participants, edge_weights, display_transform)
            for condition_metrics in (b_metrics, c_metrics):
                condition_metrics["inherited_pair_distance_median"] = _metric(
                    0.0 if same_dynamic_count else None, same_dynamic_count, "no_inherited_transition_pair")
            for condition_metrics, coordinates in ((b_metrics, b_coordinates), (c_metrics, c_coordinates)):
                all_distances = [dist(display_transform.to_pixel(*coordinates[source]),
                                      display_transform.to_pixel(*coordinates[target])) /
                                 hypot(viewport.width, viewport.height)
                                 for source, target, _ in all_bone_pairs]
                condition_metrics["all_bone_participant_distance_median"] = _metric(
                    median(all_distances) if all_distances else None, len(all_distances),
                    "no_canonical_pair_with_both_bone_endpoints")
                condition_metrics["all_bone_participant_distance_max"] = _metric(
                    max(all_distances) if all_distances else None, len(all_distances),
                    "no_canonical_pair_with_both_bone_endpoints")
            graph_metrics, graph_display, graph_counts = measure_graph_views(
                event, event_local_pairs, b_record, c_record,
                display_transform=display_transform, marker_diameter_px=marker_diameter_px)
            b_metrics.update(graph_metrics["B"])
            c_metrics.update(graph_metrics["C"])
            row = {
                "schema_version": "comparison-pair/v1", "analysis_scope": "transition_primary", "dataset": dataset,
                "window": assignment.window_id, "mode": mode, "event_group_id": event_id,
                "event_type": event["eventType"], "source_timestamp": source_timestamp,
                "target_timestamp": target_timestamp,
                "conditions": {
                    "B": {"seed": b_record["fallback_seed"], "commit": _text(b_record.get("commit"), "B commit"),
                          "source_sha256": sha256_file(b_paths[key]), "source_path": str(b_paths[key].resolve()),
                          "metrics": b_metrics},
                    "C": {"seed": None, "seed_missing_reason": "normal_run_seed_not_recorded",
                          "commit": None, "commit_missing_reason": "normal_artifact_commit_not_recorded",
                          "source_sha256": sha256_file(c_final_path),
                          "source_path": str(c_final_path.resolve()),
                          "verification_sha256": sha256_file(c_paths[key]), "metrics": c_metrics},
                },
                "paired_differences": {name: _pair(b_metrics[name], c_metrics[name]) for name in b_metrics},
                "coverage": {"eligible_dynamic_community_ids": sorted({identifier for pair in candidate_pairs for identifier in pair[:2]}),
                             "eligible_dynamic_community_count": len({identifier for pair in candidate_pairs for identifier in pair[:2]}),
                             "canonical_transition_count": len(transition_ids), "same_dynamic_transition_count": same_dynamic_count,
                             "covered_transition_count": len(candidate_pairs), "missing_bone_edge_transition_count": missing_bone_edge_count,
                             "unique_covered_pair_count": len({tuple(sorted(pair[:2])) for pair in candidate_pairs}),
                             "covered_overlap_count": sum(pair[2] for pair in candidate_pairs),
                             "all_bone_noninherited_pair_count": len(all_bone_pairs),
                             "source_participant_count": len(source_participants),
                             "target_participant_count": len(target_participants),
                             "missing_source_participant_bone_count": len(source_participants - source_candidates),
                             "missing_target_participant_bone_count": len(target_participants - target_candidates),
                             "source_bone_candidate_count": len(source_candidates),
                             "target_bone_candidate_count": len(target_candidates),
                             "coverage_fraction": len(candidate_pairs) / (len(transition_ids) - same_dynamic_count)
                             if len(transition_ids) != same_dynamic_count else None},
                "transition_pairs": [{"source_dynamic_community_id": source, "target_dynamic_community_id": target,
                                      "overlap_count": overlap} for source, target, overlap in candidate_pairs],
                "transition_mappings": transition_mappings,
                "graph_display": graph_display,
                "graph_readability_counts": graph_counts,
                "graph_view_analysis_scope": c_record["analysis_scope"],
                "input_hashes": {
                    "community-transition-graph.json": b_record["input_hashes"]["community-transition-graph.json"],
                    "window-manifest.json": b_record["input_hashes"]["window-manifest.json"],
                },
                "display": {"x_axis": asdict(display_transform.x_axis), "y_axis": asdict(display_transform.y_axis),
                            "viewport": asdict(viewport), "marker_diameter_px": marker_diameter_px,
                            "display_settings_path": str(display_settings_path.resolve()),
                            "display_settings_sha256": sha256_file(display_settings_path),
                            "axis_scope": "fixed-across-B-and-C-global-layout",
                            "participant_distance_unit": "viewport_diagonal_fraction",
                            "weighted_pair_distance_unit": "window_mean_raw_Global_Layout_units_times_aggregate_Bone_weight"},
            }
            validate_bc_comparison_row(row)
            records.append(row)
    coverage = {"analyzed_event_mode_pairs": len(records),
                "total_split_merge_events": sum(event["eventType"] in ("split", "merge")
                                                for event in canonical_graph["events"]),
                "covered_event_mode_pairs": sum(row["coverage"]["covered_transition_count"] > 0 for row in records),
                "uncovered_event_mode_pairs": sum(row["coverage"]["covered_transition_count"] == 0 for row in records),
                "comparison_exclusions": dict(sorted(exclusions.items())),
                "primary_event_types": ["split", "merge"], "duplicate_windows_are_not_independent": True}
    return records, coverage


def validate_bc_comparison_row(value: Any) -> Mapping[str, Any]:
    """Validate the shared A/B pair format and the coverage and provenance specific to B/C."""

    row = validate_comparison_row(value)
    if row.get("analysis_scope") != "transition_primary" or set(row["conditions"]) != {"B", "C"}:
        raise ValueError("B/C transition row requires transition_primary and conditions B/C")
    if row["event_type"] not in ("split", "merge"):
        raise ValueError("B/C primary event must be split or merge")
    required_metrics = {
        "participant_distance_median", "participant_distance_max", "correspondence_rank",
        "correspondence_reciprocal_rank", "nonparticipant_separation_margin", "weighted_pair_distance",
        "inherited_pair_distance_median", "all_bone_participant_distance_median",
        "all_bone_participant_distance_max", *GRAPH_FIELDS,
    }
    if set(row["conditions"]["B"]["metrics"]) != required_metrics:
        raise ValueError("B/C transition metrics are missing or unexpected")
    coverage = _object(row["coverage"], "B/C coverage")
    for name in ("canonical_transition_count", "same_dynamic_transition_count", "covered_transition_count",
                 "missing_bone_edge_transition_count", "unique_covered_pair_count", "covered_overlap_count",
                 "source_participant_count", "target_participant_count", "source_bone_candidate_count",
                 "target_bone_candidate_count"):
        if type(coverage.get(name)) is not int or coverage[name] < 0:
            raise ValueError(f"coverage.{name} must be a nonnegative integer")
    if (coverage["same_dynamic_transition_count"] + coverage["covered_transition_count"]
            + coverage["missing_bone_edge_transition_count"] != coverage["canonical_transition_count"]):
        raise ValueError("B/C transition coverage counts differ")
    for name in ("all_bone_noninherited_pair_count", "missing_source_participant_bone_count",
                 "missing_target_participant_bone_count"):
        if type(coverage.get(name)) is not int or coverage[name] < 0:
            raise ValueError(f"coverage.{name} must be a nonnegative integer")
    eligible_count = coverage["canonical_transition_count"] - coverage["same_dynamic_transition_count"]
    expected_fraction = coverage["covered_transition_count"] / eligible_count if eligible_count else None
    if coverage.get("coverage_fraction") != expected_fraction:
        raise ValueError("coverage fraction differs from transition counts")
    mappings = _array(row.get("transition_mappings"), "transition mappings")
    if len(mappings) != coverage["canonical_transition_count"]:
        raise ValueError("transition mapping count differs from coverage")
    mapping_ids = set()
    statuses = Counter()
    for value in mappings:
        mapping = _object(value, "transition mapping")
        transition_id = _text(mapping.get("transition_id"), "transition mapping ID")
        if transition_id in mapping_ids:
            raise ValueError("duplicate transition mapping ID")
        mapping_ids.add(transition_id)
        status = mapping.get("status")
        if status not in ("covered", "same_dynamic_id", "bone_endpoint_missing", "bone_transition_edge_missing"):
            raise ValueError("invalid transition mapping status")
        statuses[status] += 1
        if type(mapping.get("overlap_count")) is not int or mapping["overlap_count"] < 0:
            raise ValueError("transition mapping overlap count is invalid")
    if (statuses["covered"] != coverage["covered_transition_count"]
            or statuses["same_dynamic_id"] != coverage["same_dynamic_transition_count"]
            or statuses["bone_endpoint_missing"] + statuses["bone_transition_edge_missing"]
            != coverage["missing_bone_edge_transition_count"]):
        raise ValueError("transition mapping statuses differ from coverage")
    for name in ("B", "C"):
        _text(row["conditions"][name].get("source_path"), f"{name} source path")
    condition_c = row["conditions"]["C"]
    _text(condition_c.get("source_path"), "normal C source path")
    _text(condition_c.get("verification_sha256"), "C verification hash")
    if condition_c.get("seed") is None:
        _text(condition_c.get("seed_missing_reason"), "C seed missing reason")
    if condition_c.get("commit") is None:
        _text(condition_c.get("commit_missing_reason"), "C commit missing reason")
    input_hashes = _object(row.get("input_hashes"), "B/C canonical input hashes")
    for filename in ("community-transition-graph.json", "window-manifest.json"):
        digest = _text(input_hashes.get(filename), f"B/C {filename} hash")
        if len(digest) != 64 or any(character not in "0123456789abcdefABCDEF" for character in digest):
            raise ValueError(f"B/C {filename} hash must be SHA-256")
    display = _object(row["display"], "B/C display")
    _text(display.get("display_settings_path"), "B/C display settings path")
    digest = _text(display.get("display_settings_sha256"), "B/C display settings hash")
    if len(digest) != 64 or any(character not in "0123456789abcdefABCDEF" for character in digest):
        raise ValueError("B/C display settings hash must be SHA-256")
    if row.get("graph_view_analysis_scope") not in ("global_only", "global_and_graph"):
        raise ValueError("B/C Graph View analysis scope is invalid")
    if row["graph_view_analysis_scope"] == "global_and_graph" and not isinstance(row.get("graph_display"), dict):
        raise ValueError("verified B/C Graph View display is missing")
    if row["graph_view_analysis_scope"] == "global_and_graph" and not isinstance(row.get("graph_readability_counts"), dict):
        raise ValueError("verified B/C Graph View audit counts are missing")
    if row["graph_view_analysis_scope"] == "global_only" and row.get("graph_display") is not None:
        raise ValueError("unverified B/C Graph View display must be null")
    if row["graph_view_analysis_scope"] == "global_only" and row.get("graph_readability_counts") is not None:
        raise ValueError("unverified B/C Graph View audit counts must be null")
    return row


def summarize_bc_transition_records(records: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Summarize B minus C differences by coverage tier, counting each representative event once."""

    grouped: dict[tuple[str, str, str, str, str, str, str], list[Mapping[str, Any]]] = defaultdict(list)
    seen = set()
    for record in records:
        validated = validate_bc_comparison_row(record)
        identity = (validated["dataset"], validated["mode"], validated["event_group_id"])
        if identity in seen:
            raise ValueError("eventGroupId occurs more than once in a B/C summary group")
        seen.add(identity)
        coverage = _object(validated["coverage"], "coverage")
        covered = coverage.get("covered_transition_count")
        if type(covered) is not int or covered < 0:
            raise ValueError("covered transition count must be a nonnegative integer")
        participant_count = coverage.get("source_participant_count", 0) + coverage.get("target_participant_count", 0)
        if type(participant_count) is not int or participant_count < 0:
            raise ValueError("participant count must be a nonnegative integer")
        participant_band = "2-3" if participant_count <= 3 else "4+"
        graph_scope = validated["graph_view_analysis_scope"]
        eligible_count = coverage.get("canonical_transition_count", 0) - coverage.get("same_dynamic_transition_count", 0)
        coverage_band = "zero" if covered == 0 else "full" if covered == eligible_count else "partial"
        for coverage_scope, group_band in (("all_split_merge", "all"),
                                           ("covered_only" if covered else "uncovered_only", coverage_band)):
            grouped[(validated["dataset"], validated["mode"], validated["event_type"],
                     coverage_scope, group_band, participant_band, graph_scope)].append(validated)
    summaries = []
    higher_is_better = {"correspondence_reciprocal_rank", "nonparticipant_separation_margin",
                        "graph_correspondence_reciprocal_rank", "graph_nonparticipant_separation_margin"}
    for (dataset, mode, event_type, coverage_scope, coverage_band, participant_band, graph_scope), rows in sorted(grouped.items()):
        metrics = {}
        for metric_name in rows[0]["paired_differences"]:
            values = [row["paired_differences"][metric_name]["value"] for row in rows
                      if row["paired_differences"][metric_name]["value"] is not None]
            preferred_sign = -1 if metric_name in higher_is_better or "angle" in metric_name else 1
            ordered = sorted((row for row in rows if row["paired_differences"][metric_name]["value"] is not None),
                             key=lambda row: preferred_sign * row["paired_differences"][metric_name]["value"])
            metrics[metric_name] = {"paired_count": len(values), "median_b_minus_c": median(values) if values else None,
                                    "preferred_direction": "higher" if preferred_sign < 0 else "lower",
                                    "improved_for_c_count": sum(preferred_sign * value > 0 for value in values),
                                    "worsened_for_c_count": sum(preferred_sign * value < 0 for value in values),
                                    "worst_examples": [{"event_group_id": row["event_group_id"], "window": row["window"],
                                                        "b_minus_c": row["paired_differences"][metric_name]["value"]}
                                                       for row in ordered[:3]]}
        summaries.append({"dataset": dataset, "mode": mode, "event_type": event_type,
                          "coverage_scope": coverage_scope, "coverage_band": coverage_band,
                          "participant_count_band": participant_band, "graph_view_analysis_scope": graph_scope,
                          "event_count": len(rows), "metrics": metrics})
    return {"by_dataset_mode_event_type": summaries, "conditions": ["B", "C"],
            "paired_difference": "B minus C; positive distance/rank means C is lower"}
