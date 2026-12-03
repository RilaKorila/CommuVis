"""Map fixed display axes for one window to pixel coordinates."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable


@dataclass(frozen=True)
class AxisRange:
    minimum: float
    maximum: float

    def __post_init__(self) -> None:
        if not (isfinite(self.minimum) and isfinite(self.maximum) and self.minimum < self.maximum):
            raise ValueError("axis range must be finite and increasing")

    @property
    def span(self) -> float:
        return self.maximum - self.minimum


@dataclass(frozen=True)
class PixelViewport:
    """Plot area excluding the margins of the Plotly figure."""

    left: float
    top: float
    width: float
    height: float

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in (self.left, self.top, self.width, self.height)):
            raise ValueError("viewport values must be finite")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("viewport dimensions must be positive")


@dataclass(frozen=True)
class DisplayCoordinateTransform:
    x_axis: AxisRange
    y_axis: AxisRange
    viewport: PixelViewport

    def to_pixel(self, x: float, y: float) -> tuple[float, float]:
        if not (isfinite(x) and isfinite(y)):
            raise ValueError("coordinates must be finite")
        pixel_x = self.viewport.left + (x - self.x_axis.minimum) / self.x_axis.span * self.viewport.width
        pixel_y = self.viewport.top + (self.y_axis.maximum - y) / self.y_axis.span * self.viewport.height
        return pixel_x, pixel_y


def common_window_transform(
    coordinates: Iterable[tuple[float, float]],
    viewport: PixelViewport,
    *,
    padding_fraction: float = 0.05,
) -> DisplayCoordinateTransform:
    """Derive common axes from all timestamp coordinates and use the same pixel scale on both axes.

    Supply node coordinates for all timestamps in the window. Set the resulting axis ranges
    explicitly on every Graph View card to avoid per-card autoscaling.
    """

    points = tuple(coordinates)
    if not points:
        raise ValueError("window has no display coordinates")
    if not isfinite(padding_fraction) or padding_fraction < 0:
        raise ValueError("padding fraction must be finite and nonnegative")
    if not all(isfinite(value) for point in points for value in point):
        raise ValueError("coordinates must be finite")
    x_values = [point[0] for point in points]
    y_values = [point[1] for point in points]
    x_center = (min(x_values) + max(x_values)) / 2
    y_center = (min(y_values) + max(y_values)) / 2
    x_span = max(x_values) - min(x_values)
    y_span = max(y_values) - min(y_values)
    # Produce a deterministic range even if all coordinates coincide.
    minimum_span = 1.0
    pixels_per_unit = min(
        viewport.width / max(x_span, minimum_span),
        viewport.height / max(y_span, minimum_span),
    ) / (1 + 2 * padding_fraction)
    visible_x_span = viewport.width / pixels_per_unit
    visible_y_span = viewport.height / pixels_per_unit
    return DisplayCoordinateTransform(
        AxisRange(x_center - visible_x_span / 2, x_center + visible_x_span / 2),
        AxisRange(y_center - visible_y_span / 2, y_center + visible_y_span / 2),
        viewport,
    )
