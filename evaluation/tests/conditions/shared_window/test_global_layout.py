"""Verify that condition B optimizes the window Bone with the same five-term implementation as A."""

from math import log1p
import unittest

from evaluation.conditions.shared_window.community_graph import SharedWindowCommunity, SharedWindowCommunityGraph
from evaluation.conditions.shared_window.global_layout import optimize_shared_window_global_layout
from evaluation.datasets.window_inputs import WeightedCommunityEdge
from evaluation.layout.graph_to_optimize import EdgeToOptimize, GraphToOptimize, NodeToOptimize
from evaluation.layout.optimizer import optimize_layout


class SharedWindowGlobalLayoutTest(unittest.TestCase):
    def test_uses_same_five_terms_and_retains_transition_edges_without_effect(self) -> None:
        structural = (WeightedCommunityEdge("d0", "d1", 3),)
        transitions = (WeightedCommunityEdge("d0", "d1", 5),)
        graph = SharedWindowCommunityGraph(
            "window-0", "overview",
            (SharedWindowCommunity("d0", 2, log1p(2)), SharedWindowCommunity("d1", 1, log1p(1))),
            structural, transitions, {"d0": (0.0, 0.0), "d1": (4.0, 0.0)},
        )
        result = optimize_shared_window_global_layout(graph)
        expected = optimize_layout(
            GraphToOptimize(
                (NodeToOptimize("d0", log1p(2)), NodeToOptimize("d1", log1p(1))),
                (EdgeToOptimize("d0", "d1", 3),),
            ),
            graph.initial_coordinates,
        )
        self.assertEqual(result.final_coordinates, expected)
        without_transitions = SharedWindowCommunityGraph(
            graph.window_id, graph.mode, graph.communities, structural, (), graph.initial_coordinates,
        )
        self.assertEqual(optimize_shared_window_global_layout(without_transitions).final_coordinates, result.final_coordinates)
        self.assertEqual(result.transition_edges, transitions)
        self.assertEqual(result.transition_weight, 0.0)
        self.assertEqual(result.adopted_iteration, 200)


if __name__ == "__main__":
    unittest.main()
