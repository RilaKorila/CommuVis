"""Select a representative window and determine coverage for each event."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping


@dataclass(frozen=True)
class EventWindowAssignment:
    event_group_id: str
    window_id: str | None
    missing_reason: str | None
    occurrences_in_windows: int


@dataclass(frozen=True)
class RepresentativeWindowCoverage:
    assignments: tuple[EventWindowAssignment, ...]

    @property
    def total_events(self) -> int:
        return len(self.assignments)

    @property
    def selected_events(self) -> int:
        return sum(assignment.window_id is not None for assignment in self.assignments)

    @property
    def coverage_fraction(self) -> float | None:
        return self.selected_events / self.total_events if self.total_events else None

    @property
    def excluded_duplicate_occurrences(self) -> int:
        return sum(
            assignment.occurrences_in_windows - 1
            for assignment in self.assignments
            if assignment.window_id is not None
        )

    @property
    def missing_reason_counts(self) -> Mapping[str, int]:
        return dict(Counter(
            assignment.missing_reason
            for assignment in self.assignments
            if assignment.missing_reason is not None
        ))


def select_representative_windows(
    canonical_graph: Mapping[str, Any],
    window_manifest: Mapping[str, Any],
) -> RepresentativeWindowCoverage:
    """Choose one representative per event from the validated canonical graph and manifest."""

    timestamps = tuple(canonical_graph["timestamps"])
    index_by_timestamp = {timestamp: index for index, timestamp in enumerate(timestamps)}
    windows = tuple(window_manifest["windows"])
    assignments: list[EventWindowAssignment] = []
    for event in canonical_graph["events"]:
        event_id = event["eventGroupId"]
        occurrences = sum(event_id in window["containedEventGroupIds"] for window in windows)
        source_index = index_by_timestamp.get(event["sourceTimestamp"])
        if source_index is None:
            assignments.append(EventWindowAssignment(event_id, None, "source_timestamp_missing", occurrences))
            continue
        start_index = min(source_index, len(timestamps) - 5) if len(timestamps) >= 5 else 0
        expected_timestamps = timestamps[start_index:start_index + 5]
        candidates = [
            window for window in windows
            if window["startIndex"] == start_index and tuple(window["timestamps"]) == expected_timestamps
        ]
        if not candidates:
            reason = "representative_window_missing"
        elif len(candidates) != 1:
            reason = "representative_window_ambiguous"
        elif event["targetTimestamp"] not in expected_timestamps:
            reason = "target_timestamp_outside_window"
        elif event_id not in candidates[0]["containedEventGroupIds"]:
            reason = "event_not_listed_in_window"
        else:
            assignments.append(EventWindowAssignment(event_id, candidates[0]["windowId"], None, occurrences))
            continue
        assignments.append(EventWindowAssignment(event_id, None, reason, occurrences))
    return RepresentativeWindowCoverage(tuple(assignments))
