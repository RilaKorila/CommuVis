import unittest

from evaluation.common.display_coordinates import (
    AxisRange,
    DisplayCoordinateTransform,
    PixelViewport,
    common_window_transform,
)


class DisplayCoordinatesTest(unittest.TestCase):
    def test_axis_range_and_viewport_define_pixel_coordinates(self) -> None:
        transform = DisplayCoordinateTransform(
            AxisRange(-1, 1), AxisRange(-1, 1), PixelViewport(20, 10, 200, 200)
        )
        self.assertEqual(transform.to_pixel(-1, 1), (20, 10))
        self.assertEqual(transform.to_pixel(1, -1), (220, 210))
        self.assertEqual(transform.to_pixel(0, 0), (120, 110))

    def test_common_window_axis_preserves_aspect_ratio(self) -> None:
        viewport = PixelViewport(0, 0, 400, 200)
        transform = common_window_transform([(0, 0), (10, 10)], viewport, padding_fraction=0)
        self.assertEqual(transform.x_axis.span, 20)
        self.assertEqual(transform.y_axis.span, 10)
        self.assertEqual(transform.to_pixel(0, 0), (100, 200))
        self.assertEqual(transform.to_pixel(10, 10), (300, 0))

    def test_empty_or_invalid_input_is_rejected(self) -> None:
        viewport = PixelViewport(0, 0, 400, 200)
        with self.assertRaises(ValueError):
            common_window_transform([], viewport)
        with self.assertRaises(ValueError):
            common_window_transform([(float("nan"), 1)], viewport)
        with self.assertRaises(ValueError):
            AxisRange(2, 1)
        with self.assertRaises(ValueError):
            PixelViewport(0, 0, 0, 200)


if __name__ == "__main__":
    unittest.main()
