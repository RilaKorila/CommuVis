"""Verify condition B aggregation by window."""

from math import log1p
import unittest

from evaluation.conditions.shared_window.community_graph import build_shared_window_community_graph
from evaluation.datasets.window_inputs import Snapshot, WeightedCommunityEdge, WindowInputs


class SharedWindowCommunityGraphTest(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = WindowInputs(
            window_id="window-0", mode="overview", timestamps=(0, 1), event_group_ids=(),
            snapshots={0: Snapshot(0, {"a": ("n1", "n2")}, (), ("n1", "n2")),
                       1: Snapshot(1, {"b": ("n2",), "c": ("n3",)}, (), ("n2", "n3"))},
            canonical_graph={"communities": [
                {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "d0", "nodeIds": ["n1", "n2"]},
                {"timestamp": 1, "communityId": "b", "dynamicCommunityId": "d0", "nodeIds": ["n2"]},
                {"timestamp": 1, "communityId": "c", "dynamicCommunityId": "d1", "nodeIds": ["n3"]},
            ]},
            projections={}, bone_coordinates={"d0": (1.0, 2.0), "d1": (3.0, 4.0)},
            bone_layout_weights={"d0": log1p(3), "d1": log1p(1)},
            structural_edges=(WeightedCommunityEdge("d0", "d1", 2),),
            transition_edges=(WeightedCommunityEdge("d0", "d1", 1),),
        )

    def test_aggregates_size_and_keeps_single_initial_layout(self) -> None:
        graph = build_shared_window_community_graph(self.bundle)
        self.assertEqual([(node.dynamic_community_id, node.total_member_count) for node in graph.communities], [("d0", 3), ("d1", 1)])
        self.assertEqual(graph.initial_coordinates, {"d0": (1.0, 2.0), "d1": (3.0, 4.0)})
        self.assertEqual(graph.structural_edges, self.bundle.structural_edges)
        self.assertEqual(graph.transition_edges, self.bundle.transition_edges)

    def test_rejects_mismatched_normal_artifact_weight(self) -> None:
        from dataclasses import replace

        invalid = replace(self.bundle, bone_layout_weights={"d0": 2.0, "d1": log1p(1)})
        with self.assertRaisesRegex(ValueError, "layout weight differs"):
            build_shared_window_community_graph(invalid)


if __name__ == "__main__":
    unittest.main()
