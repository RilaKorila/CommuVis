import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from dashboard_pipeline.dashboard.dashboard_interactions import build_dashboard_interaction_script
from dashboard_pipeline.dashboard.visualize_dashboard import main, render_dashboard
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


class DashboardTest(unittest.TestCase):
    def test_interaction_script_uses_meta_kind_and_object_contract(self) -> None:
        script = build_dashboard_interaction_script()
        self.assertIn('trace.meta && trace.meta.kind === "graph-nodes"', script)
        self.assertIn('point.data.meta.kind', script)
        self.assertIn("metadata.eventGroupIds", script)
        self.assertNotIn("data[1]", script)
        self.assertNotIn("metadata.length", script)

    def test_trace_lookup_contract_is_order_independent(self) -> None:
        script = build_dashboard_interaction_script()
        graph_edges_position = script.index('trace.meta && trace.meta.kind === "graph-nodes"')
        restyle_position = script.index("plotly.restyle")
        self.assertLess(graph_edges_position, restyle_position)
        self.assertIn("nodeTraceIndex", script)
        self.assertIn("globalThis.createDashboardInteractions", script)

    def test_graph_figure_exposes_empty_community_envelope_trace(self) -> None:
        figure = build_graph_view(
            {
                "nodes": [
                    {"id": "n1", "x": 0, "y": 0, "metanodeId": "c0", "communityId": "c0", "dynamicCommunityId": "dyn-0", "eventGroupIds": []},
                ],
                "links": [],
            },
            {"dyn-0": "#2563EB"},
        )

        envelope_trace = next(
            trace for trace in figure.data
            if trace.meta["kind"] == "graph-community-envelope"
        )

        self.assertEqual(list(envelope_trace.x), [])
        self.assertEqual(list(envelope_trace.y), [])
        self.assertEqual(envelope_trace.mode, "markers")

    def test_dashboard_cli_accepts_output_html_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory) / "pipeline"
            pipeline_root.mkdir()
            (pipeline_root / "window-manifest.json").write_text(json.dumps({
                "boneModes": ["overview"],
                "windows": [{
                    "windowId": "window-0", "startIndex": 0, "timestamps": [0],
                    "containedEventGroupIds": [],
                    "layoutPaths": {"overview": "windows/window-0/overview"},
                }],
            }), encoding="utf-8")
            output_html = Path(temporary_directory) / "dashboard-overview.html"

            with mock.patch("dashboard_pipeline.dashboard.visualize_dashboard._render_pipeline_dashboard", return_value=output_html), mock.patch(
                "sys.argv", ["dashboard_pipeline.dashboard.visualize_dashboard", str(pipeline_root), "--mode", "overview", "--output-html", str(output_html)]
            ):
                self.assertEqual(main(), 0)

    def test_interaction_script_updates_graph_community_envelopes(self) -> None:
        script = build_dashboard_interaction_script()

        self.assertIn('trace.meta.kind === "graph-community-envelope"', script)
        self.assertIn("linkedTargetCommunityIds", script)
        self.assertIn("linkedTargetDynamicCommunityIds", script)
        self.assertIn("communityIds.includes(metadata.communityId)", script)
        self.assertIn('"marker.size"', script)
        self.assertIn("communityEnvelopePoints", script)

    def test_interaction_script_uses_explicit_window_catalog(self) -> None:
        script = build_dashboard_interaction_script()

        self.assertIn("selectWindowIdForFocusTimestamp", script)
        self.assertIn("selectedWindowId", script)
        self.assertIn("windowIdForCard", script)
        self.assertNotIn("visibleTimestampWindow", script)
        self.assertNotIn("Math.abs(timestamp - anchorTimestamp) <= 1", script)


if __name__ == "__main__":
    unittest.main()
