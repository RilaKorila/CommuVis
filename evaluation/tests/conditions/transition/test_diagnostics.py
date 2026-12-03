"""Verify best and final iterations and the iteration selection rule for B and C."""

from math import log1p
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.conditions.transition.artifacts import NormalConditionArtifacts
from evaluation.conditions.transition.diagnostics import diagnose_convergence
from evaluation.conditions.transition.replay import ReplayDivergenceError, replay_transition_optimization
from evaluation.datasets.window_inputs import Snapshot, WeightedCommunityEdge, WindowInputs


class ConvergenceDiagnosticsTest(unittest.TestCase):
    def test_b_diagnostic_matches_saved_layout_and_uses_same_final_rule(self) -> None:
        bundle = WindowInputs(
            "window-0", "overview", (0,), (),
            {0: Snapshot(0, {"a": ("n0",), "b": ("n1",)}, (("n0", "n1"),), ("n0", "n1"))},
            {"communities": [
                {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "d0", "nodeIds": ["n0"]},
                {"timestamp": 0, "communityId": "b", "dynamicCommunityId": "d1", "nodeIds": ["n1"]},
            ]}, {}, {"d0": (0.0, 0.0), "d1": (4.0, 0.0)},
            {"d0": log1p(1), "d1": log1p(1)},
            (WeightedCommunityEdge("d0", "d1", 1),),
            (WeightedCommunityEdge("d0", "d1", 2),),
        )
        graph = build_shared_window_community_graph(bundle)
        b_trace = replay_transition_optimization(graph, transition_coefficient=0.0)
        c_trace = replay_transition_optimization(graph)
        artifacts = NormalConditionArtifacts(bundle, Path("before"), Path("after"), Path("metrics.csv"),
                                             c_trace.final_coordinates, c_trace.metrics)
        b_record = {
            "adopted_iteration": 200,
            "layout": {"communities": [
                {"dynamic_community_id": node_id, "x": point[0], "y": point[1]}
                for node_id, point in b_trace.final_coordinates.items()
            ]},
        }
        summary = diagnose_convergence(artifacts, b_record)
        self.assertTrue(summary["adoption_matches"])
        self.assertTrue(summary["b_diagnostic_replay_matches_saved_final"])
        self.assertEqual(summary["B"]["final_iteration"], 200)
        self.assertEqual(summary["C"]["final_iteration"], 200)
        self.assertLessEqual(summary["B"]["best_total_loss"], summary["B"]["final_total_loss"])

        b_record["layout"]["communities"][0]["x"] += 10.0
        rejected = diagnose_convergence(artifacts, b_record)
        self.assertFalse(rejected["b_diagnostic_replay_matches_saved_final"])
        self.assertIsNone(rejected["B"])
        self.assertIsNotNone(rejected["b_missing_reason"])

        divergence = ReplayDivergenceError(73, {"iteration": 72, "total_loss": 9.0}, "nonfinite coordinates")
        with patch("evaluation.conditions.transition.diagnostics.replay_transition_optimization", side_effect=divergence):
            diverged = diagnose_convergence(artifacts, b_record, c_replay_divergence=divergence)
        self.assertFalse(diverged["B"]["diverged"])
        self.assertTrue(diverged["B"]["diagnostic_replay_diverged"])
        self.assertEqual(diverged["B"]["diagnostic_replay_divergence_iteration"], 73)
        self.assertEqual(diverged["B"]["diagnostic_last_finite_metrics"]["iteration"], 72)
        self.assertFalse(diverged["C"]["diverged"])
        self.assertTrue(diverged["C"]["diagnostic_replay_diverged"])
        self.assertEqual(diverged["C"]["diagnostic_replay_divergence_iteration"], 73)


if __name__ == "__main__":
    unittest.main()
