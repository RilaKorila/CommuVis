"""Save condition A results and failures by timestamp."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


from evaluation.common.run_metadata import sha256_file
from evaluation.conditions.independent.community_layout import IndependentLayoutSettings
from evaluation.conditions.independent.snapshot_layout import layout_snapshot
from evaluation.datasets.window_inputs import load_snapshot
from evaluation.layout.optimizer import LayoutOptimizationSettings


def create_independent_run_record(
    input_directory: Path,
    timestamp: int,
    *,
    dataset: str,
    seed: int,
    commit: str,
    settings: IndependentLayoutSettings = IndependentLayoutSettings(),
    optimization_settings: LayoutOptimizationSettings = LayoutOptimizationSettings(),
) -> dict[str, Any]:
    """Record the result for one snapshot independently of windows, Bone modes and other timestamps."""

    if not dataset or not dataset.strip() or not commit or not commit.strip():
        raise ValueError("dataset and commit must be nonblank")
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if optimization_settings != LayoutOptimizationSettings():
        raise ValueError("condition A run must use the fixed 200-iteration optimizer settings")
    input_paths = {
        "communities": input_directory / f"communities-{timestamp}.txt",
        "graph": input_directory / f"graph-{timestamp}.txt",
    }
    input_hashes = {
        key: sha256_file(path) if path.is_file() else None
        for key, path in input_paths.items()
    }
    record: dict[str, Any] = {
        "schema_version": "independent-layout/v2",
        "dataset": dataset,
        "condition": "A",
        "timestamp": timestamp,
        "window": None,
        "mode": None,
        "seed": seed,
        "commit": commit,
        "input_hashes": input_hashes,
        "optimizer": {
            "initial_layout": {
                "algorithm": "gephi-forceatlas2/LayoutService",
                "seed_effective": False,
                "iterations": settings.initial_iterations,
                "scaling_ratio": settings.scaling_ratio,
                "gravity": settings.gravity,
                "edge_weight_influence": settings.edge_weight_influence,
                "meta_node_base_size": settings.meta_node_base_size,
                "adjust_sizes": settings.adjust_sizes,
                "implementation_difference": "The same Kotlin LayoutService is used; A supplies one snapshot's full local-community graph instead of B/C's window Bone graph. Gephi initial positions are not seeded in either path.",
            },
            "structural_optimization": {
                "algorithm": "OptimizeLayoutService-five-terms",
                "iterations": optimization_settings.iterations,
                "learning_rate": optimization_settings.learning_rate,
                "weights": {
                    "stress": optimization_settings.weight_stress,
                    "ideal_edge_length": optimization_settings.weight_ideal_edge_length,
                    "angular": optimization_settings.weight_angular,
                    "crossing": optimization_settings.weight_crossing,
                    "overlap": optimization_settings.weight_overlap,
                    "transition": 0.0,
                },
                "boundary_learning_rate": optimization_settings.boundary_learning_rate,
                "angular_delta": optimization_settings.angular_delta,
                "adoption_rule": "final_iteration",
            },
        },
        "adopted_iteration": None,
        "status": "failed",
        "missing_reason": None,
        "failure_stage": None,
        "layout": None,
    }
    try:
        snapshot = load_snapshot(input_directory, timestamp)
    except (OSError, ValueError) as error:
        record["failure_stage"] = "input"
        record["missing_reason"] = f"{type(error).__name__}: {error}"
        return record
    try:
        layout = layout_snapshot(snapshot, seed=seed, settings=settings, optimization_settings=optimization_settings)
    except (OSError, ValueError, ArithmeticError, RuntimeError) as error:
        record["failure_stage"] = "layout"
        record["missing_reason"] = f"{type(error).__name__}: {error}"
        return record
    record["adopted_iteration"] = optimization_settings.iterations
    record["status"] = "success"
    record["layout"] = {
        "communities": [
            {
                "community_id": community.community_id,
                "node_ids": list(community.member_node_ids),
                "layout_weight": community.layout_weight,
                "initial_x": layout.initial_community_coordinates[community.community_id][0],
                "initial_y": layout.initial_community_coordinates[community.community_id][1],
                "x": layout.community_coordinates[community.community_id][0],
                "y": layout.community_coordinates[community.community_id][1],
            }
            for community in layout.community_graph.communities
        ],
        "structural_edges": [
            {
                "source": edge.source_community_id,
                "target": edge.target_community_id,
                "weight": edge.weight,
            }
            for edge in layout.community_graph.structural_edges
        ],
        "nodes": [
            {
                "id": node_id,
                "community_id": layout.node_community_ids[node_id],
                "x": coordinates[0],
                "y": coordinates[1],
            }
            for node_id, coordinates in sorted(layout.node_coordinates.items())
        ],
        "edges": [
            {"source": source, "target": target}
            for source, target in layout.edges
        ],
    }
    return record


def write_independent_run_record(record: dict[str, Any], output_path: Path) -> None:
    """Write successes and failures in a common format while preserving existing results."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8") as output_file:
        json.dump(record, output_file, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output_file.write("\n")
