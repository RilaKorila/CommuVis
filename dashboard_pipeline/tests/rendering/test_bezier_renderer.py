import unittest

from dashboard_pipeline.tests.helpers.graph_fixtures import canonical_graph, filtered_birth_death_graph, split_graph
from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import build_event_aware_alluvial_figure


class BezierRendererTest(unittest.TestCase):
    def test_timestamp_labels_are_clickable_without_events(self) -> None:
        graph = canonical_graph()
        figure = build_event_aware_alluvial_figure(graph)
        timestamp_traces = [
            trace for trace in figure.data if trace.meta["kind"] == "alluvial-timestamp"
        ]
        self.assertEqual([trace.customdata[0]["timestamp"] for trace in timestamp_traces], graph["timestamps"])
        self.assertFalse(any(trace.meta["kind"] == "alluvial-event" for trace in figure.data))
        self.assertTrue(all(trace.mode == "markers+text" for trace in timestamp_traces))

    def test_filtered_birth_death_keeps_event_tooltips_without_policy_annotation(self) -> None:
        figure = build_event_aware_alluvial_figure(filtered_birth_death_graph())
        event_traces = [trace for trace in figure.data if trace.meta["kind"] == "alluvial-event"]
        annotation_text = " ".join(annotation.text for annotation in figure.layout.annotations)

        self.assertEqual({trace.customdata[0]["eventType"] for trace in event_traces}, {"birth", "death"})
        self.assertTrue(all(trace.hovertemplate == "type=%{customdata.eventType}<extra></extra>" for trace in event_traces))
        self.assertTrue(all("event=" not in trace.hovertemplate for trace in event_traces))
        self.assertTrue(all("accepted edge" not in trace.hovertemplate for trace in event_traces))
        self.assertNotIn("birth/death =", annotation_text)

    def test_transition_flow_tooltip_omits_event_group_list(self) -> None:
        figure = build_event_aware_alluvial_figure(split_graph())
        transition_traces = [trace for trace in figure.data if trace.meta["kind"] == "alluvial-transition"]

        self.assertTrue(transition_traces)
        self.assertTrue(all("flow=%{customdata.flowCount}" in trace.hovertemplate for trace in transition_traces))
        self.assertTrue(all("events=" not in trace.hovertemplate for trace in transition_traces))


if __name__ == "__main__":
    unittest.main()
