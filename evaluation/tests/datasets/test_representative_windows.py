import unittest

from evaluation.datasets.representative_windows import select_representative_windows


class RepresentativeWindowsTest(unittest.TestCase):
    def test_source_timestamp_selects_one_window_and_counts_duplicate_occurrences(self) -> None:
        graph = {
            "timestamps": [0, 1, 2, 3, 4, 5],
            "events": [{"eventGroupId": "event-1", "sourceTimestamp": 1, "targetTimestamp": 2}],
        }
        manifest = {"windows": [
            {"windowId": "w0", "startIndex": 0, "timestamps": [0, 1, 2, 3, 4], "containedEventGroupIds": ["event-1"]},
            {"windowId": "w1", "startIndex": 1, "timestamps": [1, 2, 3, 4, 5], "containedEventGroupIds": ["event-1"]},
        ]}
        coverage = select_representative_windows(graph, manifest)
        self.assertEqual(coverage.assignments[0].window_id, "w1")
        self.assertEqual(coverage.excluded_duplicate_occurrences, 1)
        self.assertEqual(coverage.coverage_fraction, 1.0)

    def test_short_series_uses_only_window_and_missing_reason_is_recorded(self) -> None:
        graph = {
            "timestamps": [3, 4, 5],
            "events": [{"eventGroupId": "event-1", "sourceTimestamp": 3, "targetTimestamp": 4}],
        }
        manifest = {"windows": [{
            "windowId": "only", "startIndex": 0, "timestamps": [3, 4, 5],
            "containedEventGroupIds": ["event-1"],
        }]}
        self.assertEqual(select_representative_windows(graph, manifest).assignments[0].window_id, "only")
        manifest["windows"][0]["containedEventGroupIds"] = []
        coverage = select_representative_windows(graph, manifest)
        self.assertEqual(coverage.selected_events, 0)
        self.assertEqual(coverage.missing_reason_counts, {"event_not_listed_in_window": 1})

    def test_empty_events_have_undefined_coverage_fraction(self) -> None:
        coverage = select_representative_windows({"timestamps": [0], "events": []}, {"windows": []})
        self.assertIsNone(coverage.coverage_fraction)


if __name__ == "__main__":
    unittest.main()
