import math
import unittest

from evaluation.conditions.independent.community_graph import build_independent_community_graph
from evaluation.datasets.window_inputs import Snapshot


class IndependentCommunityGraphTest(unittest.TestCase):
    def test_all_local_communities_and_structural_edge_weights(self) -> None:
        snapshot = Snapshot(
            7,
            {"left": ("a", "b"), "right": ("c",), "isolated": ("d",)},
            (("a", "b"), ("a", "c"), ("b", "c"), ("a", "missing")),
            ("a", "b", "c", "d", "missing"),
        )
        graph = build_independent_community_graph(snapshot)
        self.assertEqual(graph.timestamp, 7)
        self.assertEqual([node.community_id for node in graph.communities], ["isolated", "left", "right"])
        self.assertEqual(graph.communities[1].layout_weight, math.log1p(2))
        self.assertEqual(
            [(edge.source_community_id, edge.target_community_id, edge.weight) for edge in graph.structural_edges],
            [("left", "right", 2)],
        )

if __name__ == "__main__":
    unittest.main()
