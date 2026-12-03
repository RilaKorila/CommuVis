"""Use a common diagnostic for B and C with 200 fixed iterations, final-iteration selection and intermediate deterioration."""

from __future__ import annotations

from math import isclose
from typing import Any, Mapping

from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.conditions.transition.artifacts import NormalConditionArtifacts
from evaluation.conditions.transition.replay import ReplayDivergenceError, replay_transition_optimization


def _condition_trace(metrics: tuple[Mapping[str, float | int], ...]) -> dict[str, Any]:
    best = min(metrics, key=lambda row: row["total_loss"])
    final = metrics[-1]
    return {
        "iterations_recorded": len(metrics),
        "best_iteration": best["iteration"],
        "best_total_loss": best["total_loss"],
        "final_iteration": final["iteration"],
        "final_total_loss": final["total_loss"],
        "final_worse_than_best": final["total_loss"] > best["total_loss"] + 1e-9,
        "final_minus_best": final["total_loss"] - best["total_loss"],
    }


def diagnose_convergence(
    artifacts: NormalConditionArtifacts,
    b_record: Mapping[str, Any],
    *,
    c_replay_divergence: ReplayDivergenceError | None = None,
    absolute_tolerance: float = 1e-6,
    relative_tolerance: float = 1e-6,
) -> dict[str, Any]:
    """Preserve saved B results and recompute only their iteration history. For C, read the standard metrics CSV."""

    c_trace = _condition_trace(artifacts.metrics)
    c_artifact_incomplete = c_trace["final_iteration"] != 200 or c_trace["iterations_recorded"] != 201
    result: dict[str, Any] = {
        "adoption_rule": "final_iteration",
        "adoption_matches": b_record["adopted_iteration"] == 200 and c_trace["final_iteration"] == 200 and c_trace["iterations_recorded"] == 201,
        "C": {
            **c_trace,
            "source": str(artifacts.metrics_path),
            "diverged": False,
            "artifact_incomplete": c_artifact_incomplete,
            "diagnostic_replay_diverged": c_replay_divergence is not None,
            "diagnostic_replay_divergence_iteration": c_replay_divergence.iteration if c_replay_divergence else None,
            "diagnostic_last_finite_metrics": c_replay_divergence.last_finite_metrics if c_replay_divergence else None,
        },
        "B": None,
        "b_diagnostic_replay_matches_saved_final": False,
        "b_missing_reason": None,
    }
    try:
        graph = build_shared_window_community_graph(artifacts.window_inputs)
        diagnostic = replay_transition_optimization(graph, transition_coefficient=0.0)
        saved_b_coordinates = {
            community["dynamic_community_id"]: (community["x"], community["y"])
            for community in b_record["layout"]["communities"]
        }
        matches = set(saved_b_coordinates) == set(diagnostic.final_coordinates) and all(
            isclose(saved_b_coordinates[node_id][axis], point[axis],
                    abs_tol=absolute_tolerance, rel_tol=relative_tolerance)
            for node_id, point in diagnostic.final_coordinates.items() for axis in (0, 1)
        )
        result["b_diagnostic_replay_matches_saved_final"] = matches
        if matches:
            result["B"] = {**_condition_trace(diagnostic.metrics), "source": "coefficient-0 diagnostic replay",
                           "diverged": False, "diagnostic_replay_diverged": False}
        else:
            result["b_missing_reason"] = "coefficient-0 diagnostic final coordinates differ from saved condition B"
    except ReplayDivergenceError as error:
        result["B"] = {
            "source": "coefficient-0 diagnostic replay",
            "diverged": False,
            "diagnostic_replay_diverged": True,
            "diagnostic_replay_divergence_iteration": error.iteration,
            "diagnostic_last_finite_metrics": error.last_finite_metrics,
        }
        result["b_missing_reason"] = f"coefficient-0 diagnostic replay diverged: {error}"
    except (ArithmeticError, KeyError, TypeError, ValueError) as error:
        result["b_missing_reason"] = f"coefficient-0 diagnostic replay failed: {type(error).__name__}: {error}"
    return result
