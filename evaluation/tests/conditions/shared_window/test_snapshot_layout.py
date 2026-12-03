"""Verify the application of B to snapshots and fallback placement outside the Bone."""

from math import log1p
import unittest

from evaluation.conditions.shared_window.global_layout import SharedWindowGlobalLayout
from evaluation.conditions.shared_window.snapshot_layout import layout_shared_window_snapshots
from evaluation.datasets.window_inputs import Snapshot, WindowInputs


class SharedWindowSnapshotLayoutTest(unittest.TestCase):
    def test_reuses_bone_coordinates_and_previous_timestamp_fallback(self) -> None:
        bundle = WindowInputs(
            "window-0", "overview", (0, 1), (),
            {
                0: Snapshot(0, {"selected": ("a", "b"), "outside": ("c",)}, (("a", "c"),), ("a", "b", "c")),
                1: Snapshot(1, {"selected-next": ("a",), "outside-next": ("c",)}, (("a", "c"),), ("a", "c")),
            },
            {"communities": [
                {"timestamp": 0, "communityId": "selected", "dynamicCommunityId": "d0"},
                {"timestamp": 0, "communityId": "outside", "dynamicCommunityId": "d1"},
                {"timestamp": 1, "communityId": "selected-next", "dynamicCommunityId": "d0"},
                {"timestamp": 1, "communityId": "outside-next", "dynamicCommunityId": "d1"},
            ]}, {}, {"d0": (0.0, 0.0)}, {"d0": log1p(3)}, (), (),
        )
        global_layout = SharedWindowGlobalLayout({"d0": (0.0, 0.0)}, {"d0": (2.0, 3.0)}, (), (), 0.0, 200)
        first, second = layout_shared_window_snapshots(bundle, global_layout, fallback_seed=9)
        self.assertEqual(first.community_fallbacks, {"selected": "bone", "outside": "centroid_jitter"})
        self.assertEqual(second.community_fallbacks, {"selected-next": "bone", "outside-next": "previous_timestamp"})
        self.assertEqual(first.community_coordinates["selected"], second.community_coordinates["selected-next"])
        self.assertEqual(first.community_coordinates["outside"], second.community_coordinates["outside-next"])
        self.assertEqual(first.node_community_ids["a"], "selected")
        self.assertEqual(second.node_community_ids["a"], "selected-next")
        self.assertEqual(first.edges, (("a", "c"),))
        self.assertEqual(second.edges, (("a", "c"),))
        self.assertEqual(first.node_coordinates["a"], (2.1, 3.0))


if __name__ == "__main__":
    unittest.main()
