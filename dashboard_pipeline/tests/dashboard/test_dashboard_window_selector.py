import unittest

from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName, WindowCatalogEntry
from dashboard_pipeline.dashboard.dashboard_window_selector import (
    DashboardWindowSelectionError,
    select_window_for_timestamp,
)


_OVERVIEW = BoneModeSerializedName("overview")


class DashboardWindowSelectorTest(unittest.TestCase):
    def test_focus_index_is_clamped_to_matching_catalog_start_index(self) -> None:
        windows = tuple(
            _window(start_index, tuple(range(start_index, start_index + 5)))
            for start_index in range(3)
        )

        selected = select_window_for_timestamp(
            canonical_timestamps=tuple(range(7)),
            windows=windows,
            focus_timestamp=3,
        )

        self.assertEqual(selected.window_id, "window-1")

    def test_contained_event_group_ids_do_not_control_selection(self) -> None:
        windows = (
            _window(
                0,
                (0, 1, 2, 3, 4),
                contained_event_group_ids=("selected-event",),
            ),
            _window(1, (1, 2, 3, 4, 5)),
            _window(
                2,
                (2, 3, 4, 5, 6),
                contained_event_group_ids=("other-event",),
            ),
        )

        selected = select_window_for_timestamp(
            canonical_timestamps=tuple(range(7)),
            windows=windows,
            focus_timestamp=4,
        )

        self.assertEqual(selected.window_id, "window-2")
        self.assertNotIn("selected-event", selected.contained_event_group_ids)

    def test_left_center_and_right_focus_timestamps_select_clamped_window(self) -> None:
        canonical_timestamps = tuple(range(7))
        windows = _sliding_windows(canonical_timestamps)
        cases = (
            ("left-edge", 0, 0),
            ("left-inner", 1, 0),
            ("center", 3, 1),
            ("right-inner", 5, 2),
            ("right-edge", 6, 2),
        )

        for label, focus_timestamp, expected_start_index in cases:
            with self.subTest(label=label):
                selected = select_window_for_timestamp(
                    canonical_timestamps,
                    windows,
                    focus_timestamp,
                )
                self.assertEqual(selected.start_index, expected_start_index)

    def test_one_to_four_timestamps_select_the_only_window(self) -> None:
        for timestamp_count in range(1, 5):
            canonical_timestamps = tuple(range(timestamp_count))
            windows = (_window(0, canonical_timestamps),)
            for focus_timestamp in canonical_timestamps:
                with self.subTest(
                    timestamp_count=timestamp_count,
                    focus_timestamp=focus_timestamp,
                ):
                    selected = select_window_for_timestamp(
                        canonical_timestamps,
                        windows,
                        focus_timestamp,
                    )
                    self.assertEqual(selected.start_index, 0)

    def test_exactly_five_timestamps_select_the_only_window(self) -> None:
        canonical_timestamps = (0, 1, 2, 3, 4)

        for focus_timestamp in canonical_timestamps:
            with self.subTest(focus_timestamp=focus_timestamp):
                selected = select_window_for_timestamp(
                    canonical_timestamps,
                    (_window(0, canonical_timestamps),),
                    focus_timestamp,
                )
                self.assertEqual(selected.start_index, 0)

    def test_non_contiguous_timestamps_use_canonical_index(self) -> None:
        canonical_timestamps = (10, 20, 40, 80, 160, 320, 640)

        selected = select_window_for_timestamp(
            canonical_timestamps,
            _sliding_windows(canonical_timestamps),
            focus_timestamp=80,
        )

        self.assertEqual(selected.start_index, 1)
        self.assertEqual(selected.timestamps, (20, 40, 80, 160, 320))

    def test_unknown_focus_timestamp_is_rejected(self) -> None:
        with self.assertRaisesRegex(
            DashboardWindowSelectionError,
            "focus timestamp is not in canonical timestamps",
        ):
            select_window_for_timestamp(
                canonical_timestamps=(10, 20, 40),
                windows=(_window(0, (10, 20, 40)),),
                focus_timestamp=30,
            )

    def test_missing_catalog_start_index_is_rejected(self) -> None:
        with self.assertRaisesRegex(
            DashboardWindowSelectionError,
            "start_index=1; found 0",
        ):
            select_window_for_timestamp(
                canonical_timestamps=tuple(range(7)),
                windows=(
                    _window(0, (0, 1, 2, 3, 4)),
                    _window(2, (2, 3, 4, 5, 6)),
                ),
                focus_timestamp=3,
            )

    def test_duplicate_catalog_start_index_is_rejected(self) -> None:
        with self.assertRaisesRegex(
            DashboardWindowSelectionError,
            "start_index=1; found 2",
        ):
            select_window_for_timestamp(
                canonical_timestamps=tuple(range(7)),
                windows=(
                    _window(1, (1, 2, 3, 4, 5)),
                    _window(1, (1, 2, 3, 4, 5)),
                ),
                focus_timestamp=3,
            )

    def test_events_with_same_source_timestamp_select_same_window(self) -> None:
        canonical_timestamps = tuple(range(7))
        windows = _sliding_windows(canonical_timestamps)

        first_event_window = select_window_for_timestamp(canonical_timestamps, windows, 4)
        second_event_window = select_window_for_timestamp(canonical_timestamps, windows, 4)

        self.assertIs(first_event_window, second_event_window)


def _window(
    start_index: int,
    timestamps: tuple[int, ...],
    *,
    contained_event_group_ids: tuple[str, ...] = (),
) -> WindowCatalogEntry:
    window_id = f"window-{start_index}"
    return WindowCatalogEntry(
        window_id=window_id,
        start_index=start_index,
        timestamps=timestamps,
        contained_event_group_ids=contained_event_group_ids,
        layout_paths={_OVERVIEW: f"windows/{window_id}/overview"},
    )


def _sliding_windows(
    canonical_timestamps: tuple[int, ...],
) -> tuple[WindowCatalogEntry, ...]:
    return tuple(
        _window(
            start_index,
            canonical_timestamps[start_index:start_index + 5],
        )
        for start_index in range(max(1, len(canonical_timestamps) - 4))
    )


if __name__ == "__main__":
    unittest.main()
