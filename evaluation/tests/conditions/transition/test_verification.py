"""Verify agreement with final Global and Graph Layouts and per-iteration metrics from the standard condition C run."""

from dataclasses import replace
from math import log1p
from pathlib import Path
import unittest

from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.conditions.transition.artifacts import NormalConditionArtifacts
from evaluation.conditions.transition.replay import replay_transition_optimization
from evaluation.conditions.transition.verification import verify_transition_replay
from evaluation.datasets.window_inputs import Snapshot, WeightedCommunityEdge, WindowInputs


class TransitionVerificationTest(unittest.TestCase):
    def test_matches_saved_c_and_detects_global_metrics_and_graph_mismatch(self) -> None:
        bundle = WindowInputs(
            "window-0", "overview", (0,), (),
            {0: Snapshot(0, {"a": ("n0",), "b": ("n1",)}, (("n0", "n1"),), ("n0", "n1"))},
            {"communities": [
                {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "d0", "nodeIds": ["n0"]},
                {"timestamp": 0, "communityId": "b", "dynamicCommunityId": "d1", "nodeIds": ["n1"]},
            ]},
            {}, {"d0": (0.0, 0.0), "d1": (4.0, 0.0)},
            {"d0": log1p(1), "d1": log1p(1)},
            (WeightedCommunityEdge("d0", "d1", 1),),
            (WeightedCommunityEdge("d0", "d1", 2),),
        )
        replay = replay_transition_optimization(build_shared_window_community_graph(bundle))
        bundle = replace(bundle, projections={0: {
            "nodes": [
                {"id": "n0", "communityId": "a", "dynamicCommunityId": "d0",
                 "x": replay.final_coordinates["d0"][0], "y": replay.final_coordinates["d0"][1]},
                {"id": "n1", "communityId": "b", "dynamicCommunityId": "d1",
                 "x": replay.final_coordinates["d1"][0], "y": replay.final_coordinates["d1"][1]},
            ],
            "links": [{"source": "n0", "target": "n1"}],
        }})
        artifacts = NormalConditionArtifacts(
            bundle, Path("before.json"), Path("after.json"), Path("metrics.csv"),
            replay.final_coordinates, replay.metrics,
        )
        b_record = {"fallback_seed": 7}
        verified = verify_transition_replay(artifacts, b_record)
        self.assertTrue(verified.global_coordinates_match)
        self.assertTrue(verified.metrics_match)
        self.assertTrue(verified.graph_view_match)
        self.assertEqual(verified.discrepancies, ())

        wrong_metrics = list(replay.metrics)
        wrong_metrics[-1] = {**wrong_metrics[-1], "total_loss": wrong_metrics[-1]["total_loss"] + 1.0}
        wrong_projection = {**bundle.projections[0], "nodes": [
            {**bundle.projections[0]["nodes"][0], "x": 100.0}, bundle.projections[0]["nodes"][1],
        ]}
        wrong = replace(artifacts, final_coordinates={**replay.final_coordinates, "d0": (100.0, 0.0)},
                        metrics=tuple(wrong_metrics), window_inputs=replace(bundle, projections={0: wrong_projection}))
        rejected = verify_transition_replay(wrong, b_record)
        self.assertFalse(rejected.global_coordinates_match)
        self.assertFalse(rejected.metrics_match)
        self.assertFalse(rejected.graph_view_match)


if __name__ == "__main__":
    unittest.main()
