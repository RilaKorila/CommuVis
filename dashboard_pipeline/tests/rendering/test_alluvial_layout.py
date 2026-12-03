import unittest

from dashboard_pipeline.pipeline.canonical_transition_io import validate_transition_graph
from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph, split_graph
from dashboard_pipeline.rendering import visualize_alluvial_views_bezier as alluvial_layout

from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import (
    BLOCK_WIDTH,
    MARGIN_LEFT,
    MARGIN_RIGHT,
    TIMESTAMP_SPACING,
    build_event_aware_alluvial_figure,
)


def _all_timestamps_have_communities(timestamp_count: int) -> dict:
    """Build a canonical one-to-one sequence across all timestamps, with its final edge excluded by policy."""
    graph = split_graph()
    graph["timestamps"] = list(range(timestamp_count))
    graph["communities"] = [
        {
            "timestamp": timestamp,
            "communityId": f"c{timestamp}",
            "dynamicCommunityId": "dyn-1" if timestamp == timestamp_count - 1 and timestamp_count >= 2 else "dyn-0",
            "nodeIds": ["n1", "n3"] if timestamp == timestamp_count - 1 and timestamp_count >= 2 else ["n1", "n2"],
            "size": 2,
        }
        for timestamp in range(timestamp_count)
    ]
    graph["transitions"] = [
        {
            "transitionId": f"transition:{timestamp}:c{timestamp}->{timestamp + 1}:c{timestamp + 1}",
            "sourceTimestamp": timestamp,
            "targetTimestamp": timestamp + 1,
            "sourceCommunityId": f"c{timestamp}",
            "targetCommunityId": f"c{timestamp + 1}",
            "overlapCount": 2,
            "sourceInclusion": 1.0,
            "targetInclusion": 1.0,
            "jaccard": 1.0,
            "nodeIds": ["n1", "n2"],
            "eventGroupIds": [],
        }
        for timestamp in range(max(0, timestamp_count - 2))
    ]
    graph["events"] = []
    graph["metadata"]["transitionEdgePolicy"] = {
        "minOverlapCount": 2,
        "minDirectionalInclusion": 0.1,
        "directionalInclusionMode": "source_or_target",
        "minJaccard": None,
        "jaccardMode": "confidence_only",
    }
    if timestamp_count >= 2:
        source_timestamp = timestamp_count - 2
        target_timestamp = timestamp_count - 1
        graph["events"] = [
            {
                "eventGroupId": f"event:{source_timestamp}:c{source_timestamp}:death",
                "eventType": "death",
                "sourceTimestamp": source_timestamp,
                "targetTimestamp": target_timestamp,
                "sourceCommunityIds": [f"c{source_timestamp}"],
                "targetCommunityIds": [],
                "transitionIds": [],
                "flowCount": 0,
            },
            {
                "eventGroupId": f"event:{source_timestamp}:c{target_timestamp}:birth",
                "eventType": "birth",
                "sourceTimestamp": source_timestamp,
                "targetTimestamp": target_timestamp,
                "sourceCommunityIds": [],
                "targetCommunityIds": [f"c{target_timestamp}"],
                "transitionIds": [],
                "flowCount": 0,
            },
        ]
    return graph


def _crossing_transition_graph() -> dict:
    """Build a minimal fixture whose two transitions cross when sorted by community ID."""
    graph = copied_graph()
    graph["communities"] = [
        {
            "timestamp": 0,
            "communityId": "c0-a",
            "dynamicCommunityId": "dyn-a",
            "nodeIds": ["a"],
            "size": 1,
        },
        {
            "timestamp": 0,
            "communityId": "c0-b",
            "dynamicCommunityId": "dyn-b",
            "nodeIds": ["b"],
            "size": 1,
        },
        {
            "timestamp": 1,
            "communityId": "c1-a",
            "dynamicCommunityId": "dyn-b",
            "nodeIds": ["b"],
            "size": 1,
        },
        {
            "timestamp": 1,
            "communityId": "c1-b",
            "dynamicCommunityId": "dyn-a",
            "nodeIds": ["a"],
            "size": 1,
        },
    ]
    graph["transitions"] = [
        {
            "transitionId": "transition:0:c0-a->1:c1-b",
            "sourceTimestamp": 0,
            "targetTimestamp": 1,
            "sourceCommunityId": "c0-a",
            "targetCommunityId": "c1-b",
            "overlapCount": 1,
            "sourceInclusion": 1.0,
            "targetInclusion": 1.0,
            "jaccard": 1.0,
            "nodeIds": ["a"],
            "eventGroupIds": [],
        },
        {
            "transitionId": "transition:0:c0-b->1:c1-a",
            "sourceTimestamp": 0,
            "targetTimestamp": 1,
            "sourceCommunityId": "c0-b",
            "targetCommunityId": "c1-a",
            "overlapCount": 1,
            "sourceInclusion": 1.0,
            "targetInclusion": 1.0,
            "jaccard": 1.0,
            "nodeIds": ["b"],
            "eventGroupIds": [],
        },
    ]
    graph["events"] = []
    return graph


def _count_adjacent_transition_crossings(figure) -> int:
    transition_segments_by_interval: dict[tuple[int, int], list[tuple[float, float]]] = {}
    for trace in figure.data:
        if trace.meta["kind"] != "alluvial-transition":
            continue
        metadata = trace.customdata[0]
        interval = (metadata["sourceTimestamp"], metadata["targetTimestamp"])
        transition_segments_by_interval.setdefault(interval, []).append((trace.y[0], trace.y[-1]))

    crossing_count = 0
    for transition_segments in transition_segments_by_interval.values():
        for first_index, first_segment in enumerate(transition_segments):
            for second_segment in transition_segments[first_index + 1:]:
                source_order = first_segment[0] - second_segment[0]
                target_order = first_segment[1] - second_segment[1]
                if source_order * target_order < 0:
                    crossing_count += 1
    return crossing_count


class AlluvialLayoutTest(unittest.TestCase):
    def test_single_timestamp_fixture_has_no_events(self) -> None:
        self.assertEqual(_all_timestamps_have_communities(1)["events"], [])

    def test_all_timestamps_fixture_is_canonical_transition_graph(self) -> None:
        for timestamp_count in (1, 2, 4, 9, 20):
            with self.subTest(timestamp_count=timestamp_count):
                validate_transition_graph(
                    _all_timestamps_have_communities(timestamp_count)
                )

    def test_crossing_transition_fixture_is_canonical_transition_graph(self) -> None:
        validate_transition_graph(_crossing_transition_graph())

    def test_transition_aware_ordering_reduces_adjacent_crossings(self) -> None:
        figure = build_event_aware_alluvial_figure(_crossing_transition_graph())

        self.assertEqual(_count_adjacent_transition_crossings(figure), 0)

    def test_figure_width_uses_real_interval_count_and_small_dashboard_floor(self) -> None:
        # 400 px is the midpoint of the 320 to 480 px range and a practical minimum for showing one timestamp in the Dashboard.
        minimum_usable_width = 400
        for timestamp_count in (1, 2, 4, 9, 20):
            with self.subTest(timestamp_count=timestamp_count):
                figure = build_event_aware_alluvial_figure(
                    _all_timestamps_have_communities(timestamp_count)
                )
                interval_count = max(0, timestamp_count - 1)
                content_width = (
                    MARGIN_LEFT
                    + TIMESTAMP_SPACING * interval_count
                    + BLOCK_WIDTH / 2
                    + MARGIN_RIGHT
                )
                self.assertEqual(figure.layout.width, max(minimum_usable_width, content_width))
        self.assertEqual(
            getattr(alluvial_layout, "MIN_USABLE_FIG_WIDTH", None),
            minimum_usable_width,
        )

    def test_last_block_label_and_right_side_birth_glyph_stay_inside_xaxis(self) -> None:
        for timestamp_count in (4, 9, 20):
            with self.subTest(timestamp_count=timestamp_count):
                figure = build_event_aware_alluvial_figure(
                    _all_timestamps_have_communities(timestamp_count)
                )
                xaxis_min, xaxis_max = figure.layout.xaxis.range

                last_block = max(figure.layout.shapes, key=lambda shape: shape.x1)
                self.assertLessEqual(last_block.x1, xaxis_max)
                last_label = next(
                    trace for trace in figure.data
                    if trace.meta["kind"] == "alluvial-timestamp"
                    and trace.customdata[0]["timestamp"] == timestamp_count - 1
                )
                self.assertLessEqual(last_label.x[0], xaxis_max)
                self.assertGreaterEqual(last_label.x[0], xaxis_min)
                birth_trace = next(
                    trace for trace in figure.data
                    if trace.meta["kind"] == "alluvial-event"
                    and trace.customdata[0]["eventType"] == "birth"
                )
                self.assertLessEqual(max(birth_trace.x), xaxis_max)
                self.assertGreaterEqual(min(birth_trace.x), xaxis_min)

    def test_plot_area_keeps_timestamp_centers_at_configured_spacing(self) -> None:
        for timestamp_count in (4, 9, 20):
            with self.subTest(timestamp_count=timestamp_count):
                figure = build_event_aware_alluvial_figure(
                    _all_timestamps_have_communities(timestamp_count)
                )
                self.assertEqual(figure.layout.margin.l, 0)
                self.assertEqual(figure.layout.margin.r, 0)
                xaxis_min, xaxis_max = figure.layout.xaxis.range
                plot_width = figure.layout.width - figure.layout.margin.l - figure.layout.margin.r
                rendered_spacing = TIMESTAMP_SPACING * plot_width / (xaxis_max - xaxis_min)
                self.assertEqual(rendered_spacing, TIMESTAMP_SPACING)

    def test_transition_and_event_customdata_are_objects_with_trace_kind(self) -> None:
        figure = build_event_aware_alluvial_figure(split_graph())
        transition_trace = next(trace for trace in figure.data if trace.meta["kind"] == "alluvial-transition")
        event_trace = next(trace for trace in figure.data if trace.meta["kind"] == "alluvial-event")
        self.assertIsInstance(transition_trace.customdata[0], dict)
        self.assertEqual(transition_trace.customdata[0]["eventGroupIds"], ["event:0:c0:split"])
        self.assertEqual(transition_trace.customdata[0]["sourceCommunityId"], "c0")
        self.assertEqual(transition_trace.customdata[0]["targetCommunityId"], "c1")
        self.assertTrue(transition_trace.customdata[0]["hasEvent"])
        self.assertEqual(transition_trace.customdata[0]["sourceColor"], "#2563EB")
        self.assertEqual(event_trace.customdata[0]["eventGroupId"], "event:0:c0:split")

    def test_community_customdata_includes_next_timestamp_transition_targets(self) -> None:
        figure = build_event_aware_alluvial_figure(split_graph())
        source_community_trace = next(
            trace for trace in figure.data
            if trace.meta["kind"] == "alluvial-community"
            and trace.customdata[0]["timestamp"] == 0
            and trace.customdata[0]["communityId"] == "c0"
        )

        metadata = source_community_trace.customdata[0]

        self.assertEqual(metadata["linkedTargetTimestamp"], 1)
        self.assertEqual(metadata["linkedTargetCommunityIds"], ["c1", "c2"])
        self.assertEqual(metadata["linkedTargetDynamicCommunityIds"], ["dyn-0", "dyn-1"])
        self.assertEqual(metadata["linkedSourceTimestamp"], 0)
        self.assertEqual(metadata["linkedSourceCommunityIds"], [])
        self.assertEqual(metadata["linkedSourceDynamicCommunityIds"], [])
        self.assertEqual(
            metadata["transitionIds"],
            ["transition:0:c0->1:c1", "transition:0:c0->1:c2"],
        )

        target_community_trace = next(
            trace for trace in figure.data
            if trace.meta["kind"] == "alluvial-community"
            and trace.customdata[0]["timestamp"] == 1
            and trace.customdata[0]["communityId"] == "c1"
        )

        target_metadata = target_community_trace.customdata[0]

        self.assertEqual(target_metadata["linkedSourceTimestamp"], 0)
        self.assertEqual(target_metadata["linkedSourceCommunityIds"], ["c0"])
        self.assertEqual(target_metadata["linkedSourceDynamicCommunityIds"], ["dyn-0"])
        self.assertEqual(target_metadata["linkedTargetTimestamp"], 1)
        self.assertEqual(target_metadata["linkedTargetCommunityIds"], [])
        self.assertEqual(target_metadata["linkedTargetDynamicCommunityIds"], [])
        self.assertEqual(target_metadata["transitionIds"], ["transition:0:c0->1:c1"])


if __name__ == "__main__":
    unittest.main()
