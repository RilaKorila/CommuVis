from __future__ import annotations

import unittest

from evaluation.analyses.temporal_diagnostics import measure_temporal_diagnostics
from evaluation.analyses.temporal_geometry import CommunityGeometry, GraphSnapshot, NodeGeometry
from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport


TRANSFORM = DisplayCoordinateTransform(AxisRange(0, 100), AxisRange(0, 100), PixelViewport(0, 0, 100, 100))


def snapshot(timestamp: int, points: dict[str, tuple[float, float]]) -> GraphSnapshot:
    nodes = {key: NodeGeometry(key, key, *point) for key, point in points.items()}
    communities = {key: CommunityGeometry(key, (key,), *point) for key, point in points.items()}
    return GraphSnapshot(timestamp, nodes, communities, ())


class TemporalDiagnosticsTest(unittest.TestCase):
    def test_rigid_rotation_is_diagnostic_not_screen_correction(self) -> None:
        before = snapshot(0, {"a": (10, 10), "b": (80, 10), "c": (10, 80)})
        after = snapshot(1, {"a": (80, 10), "b": (80, 80), "c": (10, 10)})
        result = measure_temporal_diagnostics(before, after, {"a", "b", "c"}, {"a", "b", "c"}, TRANSFORM)
        self.assertAlmostEqual(result["metrics"]["rigid_alignment_residual"]["value"], 0)
        self.assertEqual(result["metrics"]["rigid_alignment_residual"]["denominator"], 3)
        self.assertFalse(result["settings"]["scale_adjustment_applied"])
        self.assertGreater(result["metrics"]["left_right_reversal_rate"]["excluded_tie_pairs"], 0)

    def test_reflection_is_reported_separately(self) -> None:
        before = snapshot(0, {"a": (10, 10), "b": (80, 10), "c": (10, 80)})
        after = snapshot(1, {"a": (90, 10), "b": (20, 10), "c": (90, 80)})
        result = measure_temporal_diagnostics(before, after, {"a", "b", "c"}, {"a", "b", "c"}, TRANSFORM)
        self.assertAlmostEqual(result["metrics"]["reflected_alignment_residual"]["value"], 0)
        self.assertGreater(result["metrics"]["rigid_alignment_residual"]["value"], 0)
        self.assertTrue(result["reflection_improves_residual"])
        self.assertEqual(result["metrics"]["left_right_reversal_rate"]["count"], 2)

    def test_insufficient_or_collinear_anchors_are_missing(self) -> None:
        before = snapshot(0, {"a": (10, 10), "b": (50, 10), "c": (90, 10)})
        after = snapshot(1, {"a": (20, 10), "b": (60, 10), "c": (95, 10)})
        result = measure_temporal_diagnostics(before, after, {"a", "b", "c"}, {"a", "b", "c"}, TRANSFORM)
        self.assertIsNone(result["metrics"]["rigid_alignment_residual"]["value"])
        self.assertEqual(result["metrics"]["rigid_alignment_residual"]["missing_reason"],
                         "insufficient_or_collinear_anchors")
        self.assertIsNone(result["metrics"]["up_down_reversal_rate"]["value"])
        self.assertEqual(result["metrics"]["up_down_reversal_rate"]["excluded_tie_pairs"], 3)


if __name__ == "__main__":
    unittest.main()
