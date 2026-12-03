import json
import unittest

from dashboard_pipeline.graph.identity_palette import build_identity_color_map
from dashboard_pipeline.graph.interaction_payload import (
    build_interaction_payload,
    validate_interaction_payload,
)
from dashboard_pipeline.tests.helpers.graph_fixtures import split_graph
from dashboard_pipeline.rendering.visualize_alluvial_views import build_sankey_figure
from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import build_event_aware_alluvial_figure
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


class InteractionPayloadContractTest(unittest.TestCase):
    def test_builder_preserves_delimiter_quote_and_unicode_identifiers(self) -> None:
        unusual_identifier = 'node,colon:quote"backslash\\日本語'
        payload = build_interaction_payload(
            "graph-nodes",
            nodeId=unusual_identifier,
            communityId="community|値",
            dynamicCommunityId="dynamic,値",
            eventGroupIds=["event:1,2", 'event"二'],
        )

        decoded = json.loads(json.dumps(payload, ensure_ascii=False))

        self.assertEqual(decoded["kind"], "graph-nodes")
        self.assertEqual(decoded["nodeId"], unusual_identifier)
        self.assertEqual(decoded["eventGroupIds"], ["event:1,2", 'event"二'])
        self.assertTrue(validate_interaction_payload(decoded))

    def test_all_semantic_renderer_payloads_match_trace_kind_and_required_fields(self) -> None:
        graph_figure = build_graph_view(
            {
                "nodes": [
                    {"id": "source,\"一", "x": 0, "y": 0, "communityId": "c:0", "dynamicCommunityId": "dyn|零", "eventGroupIds": []},
                    {"id": "target\\二", "x": 1, "y": 1, "communityId": "c,1", "dynamicCommunityId": "dyn:一", "eventGroupIds": ["event,一"]},
                ],
                "links": [{"source": "source,\"一", "target": "target\\二"}],
            },
            build_identity_color_map(["dyn|零", "dyn:一"]),
        )
        bezier_figure = build_event_aware_alluvial_figure(split_graph())
        sankey_figure = build_sankey_figure(split_graph())

        for trace in graph_figure.data:
            for payload in trace.customdata:
                self.assertIsInstance(payload, dict)
                self.assertEqual(payload["kind"], trace.meta["kind"])
                self.assertTrue(validate_interaction_payload(payload))
        graph_edge_trace = next(trace for trace in graph_figure.data if trace.meta["kind"] == "graph-edges")
        self.assertEqual(len(graph_edge_trace.customdata), len(graph_edge_trace.x))
        self.assertEqual(graph_edge_trace.customdata[-1]["sourceNodeId"], 'source,"一')
        self.assertEqual(graph_edge_trace.customdata[-1]["targetNodeId"], "target\\二")

        semantic_kinds = {trace.meta["kind"] for trace in bezier_figure.data}
        self.assertIn("alluvial-community", semantic_kinds)
        self.assertIn("alluvial-timestamp", semantic_kinds)
        for trace in bezier_figure.data:
            for payload in trace.customdata:
                self.assertEqual(payload["kind"], trace.meta["kind"])
                self.assertTrue(validate_interaction_payload(payload))

        sankey_trace = sankey_figure.data[0]
        for payload in [*sankey_trace.node.customdata, *sankey_trace.link.customdata]:
            self.assertEqual(payload["kind"], sankey_trace.meta["kind"])
            self.assertTrue(validate_interaction_payload(payload))

    def test_semantic_trace_discovery_is_independent_of_trace_order(self) -> None:
        figure = build_event_aware_alluvial_figure(split_graph())
        traces = list(reversed(figure.data))

        communities = [trace for trace in traces if trace.meta["kind"] == "alluvial-community"]
        transitions = [trace for trace in traces if trace.meta["kind"] == "alluvial-transition"]

        self.assertEqual(len(communities), len(split_graph()["communities"]))
        self.assertEqual(len(transitions), len(split_graph()["transitions"]))
        self.assertEqual(communities[0].customdata[0]["kind"], "alluvial-community")


if __name__ == "__main__":
    unittest.main()
