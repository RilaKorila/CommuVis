"""Verify the six-term rerun used to check condition C."""

from math import log1p
import unittest

from evaluation.conditions.shared_window.community_graph import SharedWindowCommunity, SharedWindowCommunityGraph
from evaluation.conditions.shared_window.global_layout import optimize_shared_window_global_layout
from evaluation.conditions.transition.replay import ReplayDivergenceError, replay_transition_optimization
from evaluation.datasets.window_inputs import WeightedCommunityEdge


class TransitionReplayTest(unittest.TestCase):
    def test_zero_coefficient_matches_current_shared_layout_with_all_five_terms(self) -> None:
        graph = SharedWindowCommunityGraph(
            "window-0", "overview",
            tuple(SharedWindowCommunity(node_id, 1, log1p(1)) for node_id in "abcde"),
            tuple(WeightedCommunityEdge(source, target, 1) for source, target in (
                ("a", "b"), ("a", "c"), ("b", "d"), ("c", "e"),
            )),
            (WeightedCommunityEdge("b", "e", 2),),
            {"a": (0.0, 0.0), "b": (10.0, 10.0), "c": (10.0, -10.0),
             "d": (20.0, -5.0), "e": (20.0, 5.0)},
        )
        b_layout = optimize_shared_window_global_layout(graph)
        diagnostic_b = replay_transition_optimization(graph, transition_coefficient=0.0)

        for node_id, expected_point in b_layout.final_coordinates.items():
            for actual, expected in zip(diagnostic_b.final_coordinates[node_id], expected_point):
                self.assertAlmostEqual(actual, expected, delta=1e-8)
        self.assertEqual(len(diagnostic_b.metrics), b_layout.adopted_iteration + 1)

    def test_transition_weight_one_moves_pair_and_records_every_iteration(self) -> None:
        graph = SharedWindowCommunityGraph(
            "window-0", "overview",
            (SharedWindowCommunity("d0", 1, log1p(1)), SharedWindowCommunity("d1", 1, log1p(1))),
            (WeightedCommunityEdge("d0", "d1", 1),),
            (WeightedCommunityEdge("d0", "d1", 2),),
            {"d0": (0.0, 0.0), "d1": (4.0, 0.0)},
        )
        replay = replay_transition_optimization(graph)
        b_layout = optimize_shared_window_global_layout(graph)
        self.assertEqual(len(replay.metrics), 201)
        self.assertEqual([row["iteration"] for row in replay.metrics], list(range(201)))
        self.assertAlmostEqual(replay.metrics[0]["transition_displacement"], 8.0)
        c_distance = replay.final_coordinates["d1"][0] - replay.final_coordinates["d0"][0]
        b_distance = b_layout.final_coordinates["d1"][0] - b_layout.final_coordinates["d0"][0]
        self.assertLess(c_distance, b_distance)
        self.assertGreater(replay.metrics[-1]["transition_displacement"], 0.0)
        diagnostic_b = replay_transition_optimization(graph, transition_coefficient=0.0)
        for node_id in b_layout.final_coordinates:
            self.assertAlmostEqual(diagnostic_b.final_coordinates[node_id][0], b_layout.final_coordinates[node_id][0])

    def test_empty_structural_and_transition_edges_do_not_divide_by_zero(self) -> None:
        graph = SharedWindowCommunityGraph(
            "window-0", "overview", (SharedWindowCommunity("single", 1, log1p(1)),),
            (), (), {"single": (2.0, 3.0)},
        )
        replay = replay_transition_optimization(graph)
        self.assertEqual(replay.final_coordinates, {"single": (2.0, 3.0)})
        self.assertEqual(replay.metrics[-1]["total_loss"], 0.0)

    def test_nonfinite_initial_metrics_report_divergence_iteration(self) -> None:
        graph = SharedWindowCommunityGraph(
            "window-0", "overview",
            (SharedWindowCommunity("d0", 1, log1p(1)), SharedWindowCommunity("d1", 1, log1p(1))),
            (WeightedCommunityEdge("d0", "d1", 1),), (),
            {"d0": (1e308, 0.0), "d1": (-1e308, 0.0)},
        )
        with self.assertRaises(ReplayDivergenceError) as caught:
            replay_transition_optimization(graph)
        self.assertEqual(caught.exception.iteration, 0)
        self.assertEqual(caught.exception.last_finite_metrics, {})


if __name__ == "__main__":
    unittest.main()
