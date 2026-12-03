"""Save the result or failure of each condition B window in machine-readable form."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluation.common.run_metadata import sha256_file
from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.conditions.shared_window.global_layout import optimize_shared_window_global_layout
from evaluation.conditions.shared_window.snapshot_layout import layout_shared_window_snapshots
from evaluation.datasets.window_inputs import load_window_inputs
from evaluation.layout.optimizer import LayoutOptimizationSettings


def create_shared_window_run_record(
    input_directory: Path,
    layout_root: Path,
    window_id: str,
    mode: str,
    *,
    dataset: str,
    fallback_seed: int,
    commit: str,
) -> dict[str, Any]:
    """Generate raw B coordinates while preserving source artifacts. The comparison step chooses display axes."""

    if any(not value or not value.strip() for value in (window_id, mode, dataset, commit)):
        raise ValueError("window, mode, dataset and commit must be nonblank")
    if type(fallback_seed) is not int:
        raise ValueError("fallback seed must be an integer")
    settings = LayoutOptimizationSettings()
    record: dict[str, Any] = {
        "schema_version": "shared-window-layout/v1",
        "condition": "B",
        "dataset": dataset,
        "window": window_id,
        "mode": mode,
        "fallback_seed": fallback_seed,
        "commit": commit,
        "source_artifact": str(layout_root.resolve()),
        "input_hashes": {
            name: sha256_file(layout_root / name) if (layout_root / name).is_file() else None
            for name in ("community-transition-graph.json", "window-manifest.json")
        },
        "optimizer": {
            "algorithm": "OptimizeLayoutService-five-terms",
            "iterations": settings.iterations,
            "learning_rate": settings.learning_rate,
            "weights": {
                "stress": settings.weight_stress,
                "ideal_edge_length": settings.weight_ideal_edge_length,
                "angular": settings.weight_angular,
                "crossing": settings.weight_crossing,
                "overlap": settings.weight_overlap,
                "transition": 0.0,
            },
            "boundary_learning_rate": settings.boundary_learning_rate,
            "angular_delta": settings.angular_delta,
            "adoption_rule": "final_iteration",
        },
        "adopted_iteration": None,
        "status": "failed",
        "failure_stage": None,
        "missing_reason": None,
        "layout": None,
    }
    try:
        window_inputs = load_window_inputs(input_directory, layout_root, window_id, mode)
        manifest = json.loads((layout_root / "window-manifest.json").read_text(encoding="utf-8"))
        window_manifest = next(window for window in manifest["windows"] if window["windowId"] == window_id)
        normal_layout_directory = layout_root / window_manifest["layoutPaths"][mode]
        initial_artifact = normal_layout_directory / "graph-global-before.json"
        record["source_initial_global_layout"] = str(initial_artifact.resolve())
        record["input_hashes"]["graph-global-before"] = sha256_file(initial_artifact)
        record["timestamps"] = list(window_inputs.timestamps)
        record["event_group_ids"] = list(window_inputs.event_group_ids)
        for timestamp in window_inputs.timestamps:
            for kind, path in (
                ("communities", input_directory / f"communities-{timestamp}.txt"),
                ("graph", input_directory / f"graph-{timestamp}.txt"),
            ):
                record["input_hashes"][f"{kind}-{timestamp}"] = sha256_file(path)
        graph = build_shared_window_community_graph(window_inputs)
    except (OSError, KeyError, StopIteration, TypeError, ValueError) as error:
        record["failure_stage"] = "input"
        record["missing_reason"] = f"{type(error).__name__}: {error}"
        return record
    try:
        global_layout = optimize_shared_window_global_layout(graph, settings=settings)
        snapshots = layout_shared_window_snapshots(window_inputs, global_layout, fallback_seed=fallback_seed)
    except (ArithmeticError, KeyError, OSError, TypeError, ValueError) as error:
        record["failure_stage"] = "layout"
        record["missing_reason"] = f"{type(error).__name__}: {error}"
        return record
    record["status"] = "success"
    record["adopted_iteration"] = settings.iterations
    record["layout"] = {
        "communities": [
            {
                "dynamic_community_id": community.dynamic_community_id,
                "total_member_count": community.total_member_count,
                "layout_weight": community.layout_weight,
                "initial_x": global_layout.initial_coordinates[community.dynamic_community_id][0],
                "initial_y": global_layout.initial_coordinates[community.dynamic_community_id][1],
                "x": global_layout.final_coordinates[community.dynamic_community_id][0],
                "y": global_layout.final_coordinates[community.dynamic_community_id][1],
            }
            for community in graph.communities
        ],
        "structural_edges": [edge.__dict__ for edge in global_layout.structural_edges],
        "transition_edges": [edge.__dict__ for edge in global_layout.transition_edges],
        "transition_weight": global_layout.transition_weight,
        "fallback": {
            "rule": "bone -> previous timestamp dynamic ID -> centroid jitter",
            "seed_effective": True,
            "normal_run_rng_difference": "B uses a recorded Python seed; normal LocalLayoutService uses Kotlin Random.Default.",
            "anchor_unavailable_reason": "The normal Global Layout artifact contains only Bone-to-Bone structural edges, so no Bone-outside anchor can be reconstructed.",
        },
        "snapshots": [
            {
                "timestamp": snapshot.timestamp,
                "communities": [
                    {
                        "community_id": community_id,
                        "dynamic_community_id": next(
                            snapshot.node_dynamic_community_ids[node_id]
                            for node_id in window_inputs.snapshots[snapshot.timestamp].communities[community_id]
                        ),
                        "node_ids": list(window_inputs.snapshots[snapshot.timestamp].communities[community_id]),
                        "x": center[0], "y": center[1],
                        "fallback": snapshot.community_fallbacks[community_id],
                    }
                    for community_id, center in snapshot.community_coordinates.items()
                ],
                "nodes": [
                    {
                        "id": node_id,
                        "community_id": snapshot.node_community_ids[node_id],
                        "dynamic_community_id": snapshot.node_dynamic_community_ids[node_id],
                        "x": point[0], "y": point[1],
                    }
                    for node_id, point in sorted(snapshot.node_coordinates.items())
                ],
                "edges": [{"source": source, "target": target} for source, target in snapshot.edges],
            }
            for snapshot in snapshots
        ],
    }
    return record


def write_shared_window_run_record(record: dict[str, Any], output_path: Path) -> None:
    """Require new output paths to preserve existing results."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8") as output_file:
        json.dump(record, output_file, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output_file.write("\n")
