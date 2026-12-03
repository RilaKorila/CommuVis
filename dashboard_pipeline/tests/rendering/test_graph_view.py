import unittest

from dashboard_pipeline.graph.identity_palette import build_identity_color_map
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


class GraphViewContractTest(unittest.TestCase):
    def test_graph_node_trace_has_object_customdata_and_semantic_kind(self) -> None:
        colors = build_identity_color_map(["dyn-0"])
        figure = build_graph_view(
            {"nodes": [{"id": "n1", "x": 0, "y": 0, "communityId": "c0", "dynamicCommunityId": "dyn-0", "eventGroupIds": ["e1", "e2"]}], "links": []},
            colors,
        )
        node_trace = next(trace for trace in figure.data if trace.meta["kind"] == "graph-nodes")
        self.assertEqual(node_trace.customdata[0]["eventGroupIds"], ["e1", "e2"])
        self.assertEqual(node_trace.customdata[0]["communityId"], "c0")
        self.assertEqual(node_trace.customdata[0]["dynamicCommunityId"], "dyn-0")
        self.assertEqual(node_trace.marker.color[0], colors["dyn-0"])
        self.assertEqual(
            node_trace.hovertemplate,
            "id=%{customdata.nodeId}<br>dynamicCommunityId=%{customdata.dynamicCommunityId}<extra></extra>",
        )
        self.assertNotIn("customdata.communityId", node_trace.hovertemplate)
        self.assertNotIn("events", node_trace.hovertemplate)


if __name__ == "__main__":
    unittest.main()
