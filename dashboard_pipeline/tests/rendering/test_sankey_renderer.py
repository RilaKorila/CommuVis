import unittest

from dashboard_pipeline.tests.helpers.graph_fixtures import filtered_birth_death_graph, split_graph
from dashboard_pipeline.rendering.visualize_alluvial_views import build_sankey_figure


class SankeyRendererTest(unittest.TestCase):
    def test_renderer_consumes_canonical_model_and_preserves_object_contract(self) -> None:
        figure = build_sankey_figure(split_graph())
        trace = figure.data[0]
        self.assertEqual(trace.meta["kind"], "alluvial-sankey")
        self.assertIsInstance(trace.link.customdata[0], dict)
        self.assertEqual(trace.link.customdata[0]["eventGroupIds"], ["event:0:c0:split"])

    def test_birth_death_policy_semantics_are_visible_in_hover_and_legend(self) -> None:
        figure = build_sankey_figure(filtered_birth_death_graph())
        trace = figure.data[0]
        legend_text = " ".join(annotation.text for annotation in figure.layout.annotations)

        self.assertIn("accepted incoming/outgoing edge", trace.node.hovertemplate)
        self.assertIn("policy適用後", legend_text)
        self.assertIn("物理的な出現・消滅ではない", legend_text)


if __name__ == "__main__":
    unittest.main()
