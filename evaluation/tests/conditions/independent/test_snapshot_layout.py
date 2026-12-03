import unittest
from unittest.mock import patch

from evaluation.conditions.independent.snapshot_layout import layout_snapshot
from evaluation.datasets.window_inputs import Snapshot


class IndependentSnapshotLayoutTest(unittest.TestCase):
    def test_snapshot_layout_is_independent_of_any_other_timestamp(self) -> None:
        snapshot = Snapshot(3, {"left": ("a", "b"), "right": ("c",)}, (("a", "c"),), ("a", "b", "c"))
        with patch("evaluation.conditions.independent.snapshot_layout.generate_community_coordinates", return_value={"left": (0.0, 0.0), "right": (2.0, 0.0)}):
            layout = layout_snapshot(snapshot, seed=12)
            self.assertEqual(layout, layout_snapshot(snapshot, seed=12))
        self.assertEqual(set(layout.community_coordinates), {"left", "right"})
        self.assertEqual(set(layout.node_coordinates), {"a", "b", "c"})
        self.assertEqual(layout.node_community_ids["c"], "right")
        self.assertEqual(layout.edges, (("a", "c"),))

    def test_unassigned_node_is_not_silently_dropped(self) -> None:
        snapshot = Snapshot(3, {"left": ("a",)}, (("a", "b"),), ("a", "b"))
        with patch("evaluation.conditions.independent.snapshot_layout.generate_community_coordinates", return_value={"left": (0.0, 0.0)}):
            with self.assertRaisesRegex(ValueError, "without a local community"):
                layout_snapshot(snapshot, seed=1)


if __name__ == "__main__":
    unittest.main()
