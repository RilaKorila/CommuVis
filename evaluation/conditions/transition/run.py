"""Read saved B and standard C results and save the comparison."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evaluation.common.run_metadata import sha256_file
from evaluation.conditions.transition.artifacts import NormalMetricsDivergenceError, load_normal_condition_artifacts
from evaluation.conditions.transition.diagnostics import diagnose_convergence
from evaluation.conditions.transition.replay import ReplayDivergenceError
from evaluation.conditions.transition.verification import verify_transition_replay


def create_transition_verification_record(
    input_directory: Path,
    layout_root: Path,
    b_record_path: Path,
    *,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Use saved C outputs as authoritative and rerun coefficient 1 solely to verify agreement."""

    if absolute_tolerance < 0 or relative_tolerance < 0:
        raise ValueError("comparison tolerances must be nonnegative")
    result: dict[str, Any] = {
        "schema_version": "transition-verification/v1",
        "condition": "C",
        "normal_artifact_root": str(layout_root.resolve()),
        "b_record_path": str(b_record_path.resolve()),
        "b_record_sha256": None,
        "status": "failed",
        "failure_stage": None,
        "missing_reason": None,
        "analysis_scope": "none",
        "tolerances": {"absolute": absolute_tolerance, "relative": relative_tolerance},
        "normal_artifacts": None,
        "verification": None,
        "convergence": None,
    }
    try:
        result["b_record_sha256"] = sha256_file(b_record_path)
        b_record = json.loads(b_record_path.read_text(encoding="utf-8"))
        artifacts = load_normal_condition_artifacts(input_directory, layout_root, b_record)
        result["dataset"] = b_record["dataset"]
        result["window"] = b_record["window"]
        result["mode"] = b_record["mode"]
        result["timestamps"] = list(artifacts.window_inputs.timestamps)
        result["normal_artifacts"] = {
            "initial_global": str(artifacts.initial_path.resolve()),
            "final_global": str(artifacts.final_path.resolve()),
            "optimization_metrics": str(artifacts.metrics_path.resolve()),
            "final_global_sha256": sha256_file(artifacts.final_path),
            "optimization_metrics_sha256": sha256_file(artifacts.metrics_path),
            "graph_views": {
                str(timestamp): str((artifacts.final_path.parent / f"graph-{timestamp}.json").resolve())
                for timestamp in artifacts.window_inputs.timestamps
            },
            "graph_view_sha256": {
                str(timestamp): sha256_file(artifacts.final_path.parent / f"graph-{timestamp}.json")
                for timestamp in artifacts.window_inputs.timestamps
            },
        }
    except NormalMetricsDivergenceError as error:
        result["status"] = "unverified"
        result["analysis_scope"] = "exploratory_only"
        result["missing_reason"] = str(error)
        result["convergence"] = {
            "C": {
                "diverged": True,
                "source": "normal C optimization metrics CSV",
                "diagnostic_replay_diverged": False,
                "divergence_iteration": error.iteration,
                "last_finite_metrics": error.last_finite_metrics,
            },
            "B": None,
            "b_missing_reason": "normal C metrics diverged before input verification completed",
        }
        return result
    except (OSError, KeyError, StopIteration, TypeError, ValueError) as error:
        result["failure_stage"] = "input"
        result["missing_reason"] = f"{type(error).__name__}: {error}"
        return result
    try:
        verification = verify_transition_replay(
            artifacts, b_record,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        convergence = diagnose_convergence(
            artifacts, b_record,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
    except ReplayDivergenceError as error:
        result["verification"] = {
            "global_coordinates_match": False,
            "metrics_match": False,
            "graph_view_match": False,
            "discrepancies": [f"coefficient-1 diagnostic replay diverged: {error}"],
        }
        result["convergence"] = diagnose_convergence(
            artifacts, b_record, c_replay_divergence=error,
            absolute_tolerance=absolute_tolerance,
            relative_tolerance=relative_tolerance,
        )
        result["status"] = "unverified"
        result["analysis_scope"] = "exploratory_only"
        result["missing_reason"] = f"coefficient-1 diagnostic replay diverged: {error}"
        return result
    except (ArithmeticError, KeyError, TypeError, ValueError) as error:
        result["failure_stage"] = "replay"
        result["missing_reason"] = f"{type(error).__name__}: {error}"
        return result
    result["verification"] = {
        "global_coordinates_match": verification.global_coordinates_match,
        "metrics_match": verification.metrics_match,
        "graph_view_match": verification.graph_view_match,
        "max_global_coordinate_delta": verification.max_global_coordinate_delta,
        "max_metric_delta": verification.max_metric_delta,
        "max_graph_coordinate_delta": verification.max_graph_coordinate_delta,
        "discrepancies": list(verification.discrepancies),
    }
    result["convergence"] = convergence
    if verification.global_coordinates_match and verification.metrics_match and convergence["adoption_matches"] and convergence["b_diagnostic_replay_matches_saved_final"]:
        result["analysis_scope"] = "global_and_graph" if verification.graph_view_match else "global_only"
    else:
        result["analysis_scope"] = "exploratory_only"
    result["status"] = "verified" if result["analysis_scope"] == "global_and_graph" else "unverified"
    if result["status"] == "unverified":
        result["missing_reason"] = "; ".join(verification.discrepancies) or convergence["b_missing_reason"] or "B/C adoption rule differs"
    return result


def write_transition_verification_record(record: dict[str, Any], output_path: Path) -> None:
    """Write new evaluation files while preserving standard pipeline artifacts."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("x", encoding="utf-8") as output_file:
        json.dump(record, output_file, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output_file.write("\n")
