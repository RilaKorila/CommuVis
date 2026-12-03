"""Select the layout window for the requested timestamp."""

from __future__ import annotations

from dashboard_pipeline.dashboard.dashboard_window_catalog import WindowCatalogEntry


class DashboardWindowSelectionError(ValueError):
    """Raised when the layout window cannot be selected uniquely."""


def select_window_for_timestamp(
    canonical_timestamps: tuple[int, ...],
    windows: tuple[WindowCatalogEntry, ...],
    focus_timestamp: int,
) -> WindowCatalogEntry:
    """Return one precomputed display window for the requested timestamp."""

    if type(focus_timestamp) is not int:
        raise DashboardWindowSelectionError("focus_timestamp must be an integer")
    try:
        focus_index = canonical_timestamps.index(focus_timestamp)
    except ValueError as error:
        raise DashboardWindowSelectionError(
            f"focus timestamp is not in canonical timestamps: {focus_timestamp}"
        ) from error

    maximum_start_index = max(0, len(canonical_timestamps) - 5)
    selected_start_index = min(max(focus_index - 2, 0), maximum_start_index)
    matched_window: WindowCatalogEntry | None = None
    matched_window_count = 0
    for window in windows:
        if window.start_index == selected_start_index:
            matched_window = window
            matched_window_count += 1

    if matched_window_count != 1 or matched_window is None:
        raise DashboardWindowSelectionError(
            "window catalog must contain exactly one entry for "
            f"start_index={selected_start_index}; found {matched_window_count}"
        )
    return matched_window
