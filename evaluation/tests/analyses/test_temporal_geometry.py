from __future__ import annotations

from math import hypot
import unittest

from evaluation.analyses.temporal_geometry import (
    CommunityGeometry, GraphSnapshot, NodeGeometry, measure_temporal_geometry,
)
from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport


TRANSFORM = DisplayCoordinateTransform(AxisRange(0, 100), AxisRange(0, 100), PixelViewport(0, 0, 100, 100))


class TemporalGeometryTest(unittest.TestCase):
    def test_movement_relative_placement_and_invariant_region(self) -> None:
        before = GraphSnapshot(0, {
            "a": NodeGeometry("one", "d1", 10, 10),
            "b": NodeGeometry("one", "d1", 20, 10),
            "c": NodeGeometry("two", "d2", 70, 10),
        }, {
            "d1": CommunityGeometry("one", ("a", "b"), 15, 10),
            "d2": CommunityGeometry("two", ("c",), 70, 10),
        }, (("a", "b"),))
        after = GraphSnapshot(1, {
            "a": NodeGeometry("one-new", "d1", 20, 10),
            "b": NodeGeometry("one-new", "d1", 30, 10),
            "c": NodeGeometry("two-new", "d2", 70, 10),
        }, {
            "d1": CommunityGeometry("one-new", ("a", "b"), 25, 10),
            "d2": CommunityGeometry("two-new", ("c",), 70, 10),
        }, (("a", "b"),))
        result = measure_temporal_geometry(before, after, {"d1", "d2"}, TRANSFORM)
        metrics = result["metrics"]
        self.assertEqual(metrics["community_centroid_movement"]["denominator"], 2)
        self.assertAlmostEqual(metrics["community_centroid_movement"]["value"], 5 / hypot(100, 100))
        self.assertAlmostEqual(metrics["relative_community_distance_change"]["value"], 10 / hypot(100, 100))
        self.assertEqual(metrics["common_node_movement_unchanged_membership"]["denominator"], 3)
        self.assertIsNone(metrics["common_node_movement_changed_membership"]["value"])
        self.assertEqual(result["details"]["invariant_dynamic_community_ids"], ["d1", "d2"])
        self.assertEqual(metrics["invariant_node_movement"]["denominator"], 3)

    def test_changed_membership_and_changed_topology_are_separate(self) -> None:
        before = GraphSnapshot(0, {
            "a": NodeGeometry("one", "d1", 0, 0),
            "b": NodeGeometry("one", "d1", 10, 0),
            "c": NodeGeometry("two", "d2", 20, 0),
        }, {
            "d1": CommunityGeometry("one", ("a", "b"), 5, 0),
            "d2": CommunityGeometry("two", ("c",), 20, 0),
        }, (("a", "b"),))
        after = GraphSnapshot(1, {
            "a": NodeGeometry("one", "d1", 0, 0),
            "b": NodeGeometry("two", "d2", 11, 0),
            "c": NodeGeometry("two", "d2", 20, 0),
        }, {
            "d1": CommunityGeometry("one", ("a",), 0, 0),
            "d2": CommunityGeometry("two", ("b", "c"), 15.5, 0),
        }, (("b", "c"),))
        result = measure_temporal_geometry(before, after, {"d1", "d2"}, TRANSFORM)
        self.assertEqual(result["metrics"]["common_node_movement_changed_membership"]["denominator"], 1)
        self.assertEqual(result["details"]["invariant_dynamic_community_ids"], [])
        self.assertIsNone(result["metrics"]["invariant_community_centroid_movement"]["value"])

    def test_empty_eligible_set_is_missing_not_zero(self) -> None:
        before = GraphSnapshot(0, {}, {}, ())
        after = GraphSnapshot(1, {}, {}, ())
        result = measure_temporal_geometry(before, after, set(), TRANSFORM)
        for metric in result["metrics"].values():
            self.assertIsNone(metric["value"])
            self.assertEqual(metric["denominator"], 0)
            self.assertEqual(metric["missing_reason"], "no_eligible_entities")


if __name__ == "__main__":
    unittest.main()
