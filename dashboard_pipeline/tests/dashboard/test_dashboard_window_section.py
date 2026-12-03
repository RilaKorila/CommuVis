import unittest
from inspect import signature
import re

import plotly.graph_objects as go

from dashboard_pipeline.dashboard.dashboard_window_artifact_source import WindowTransitionBundle
from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName
from dashboard_pipeline.dashboard.dashboard_window_section import DashboardWindowSection


_OVERVIEW = BoneModeSerializedName("overview")


class DashboardWindowSectionTest(unittest.TestCase):
    def test_builds_graph_cards_in_bundle_timestamp_order(self) -> None:
        window_bundle = WindowTransitionBundle(
            window_id="window-0",
            bone_mode_serialized_name=_OVERVIEW,
            timestamps=(10, 20),
            graph_layouts_by_timestamp={
                20: _graph_layout("node-20", "dynamic-20", 20.0),
                10: _graph_layout("node-10", "dynamic-10", 10.0),
            },
        )

        section = DashboardWindowSection.build(
            window_bundle,
            {
                "dynamic-10": "#101010",
                "dynamic-20": "#202020",
            },
        )

        self.assertEqual(section.window_id, "window-0")
        self.assertIs(section.bone_mode_serialized_name, _OVERVIEW)
        self.assertEqual(
            tuple(card.timestamp for card in section.graph_cards),
            (10, 20),
        )
        self.assertTrue(
            all(isinstance(card.figure, go.Figure) for card in section.graph_cards)
        )
        self.assertEqual(section.graph_cards[0].figure.layout.margin.l, 20)
        self.assertEqual(section.graph_cards[0].figure.layout.margin.r, 20)
        self.assertEqual(section.graph_cards[0].figure.layout.margin.t, 10)
        self.assertEqual(section.graph_cards[0].figure.layout.margin.b, 20)

    def test_renders_all_graph_cards_with_explicit_window_mode_and_timestamp(self) -> None:
        section = DashboardWindowSection.build(
            WindowTransitionBundle(
                window_id="window-0",
                bone_mode_serialized_name=_OVERVIEW,
                timestamps=(10, 20),
                graph_layouts_by_timestamp={
                    10: _graph_layout("node-10", "dynamic-10", 10.0),
                    20: _graph_layout("node-20", "dynamic-20", 20.0),
                },
            ),
            {
                "dynamic-10": "#101010",
                "dynamic-20": "#202020",
            },
        )

        section_html = section.render()

        self.assertIn(
            'class="dashboard-window-section" data-window-id="window-0" '
            'data-mode="overview"',
            section_html,
        )
        for timestamp in (10, 20):
            with self.subTest(timestamp=timestamp):
                self.assertIn(
                    f'class="graph-card" data-window-id="window-0" '
                    f'data-mode="overview" data-timestamp="{timestamp}"',
                    section_html,
                )
                self.assertIn(
                    'id="graph-view-',
                    section_html,
                )
        self.assertEqual(section_html.count('class="graph-card"'), 2)
        self.assertEqual(
            len(set(re.findall(r'id="(graph-view-[0-9a-f]{64})"', section_html))),
            2,
        )

    def test_preserves_graph_layout_coordinates_and_actual_edges(self) -> None:
        graph_layout = {
            "nodes": [
                {
                    "id": "node-a",
                    "x": 1.25,
                    "y": 2.5,
                    "communityId": "community-a",
                    "dynamicCommunityId": "dynamic-a",
                    "eventGroupIds": [],
                },
                {
                    "id": "node-b",
                    "x": 8.75,
                    "y": 9.5,
                    "communityId": "community-b",
                    "dynamicCommunityId": "dynamic-b",
                    "eventGroupIds": [],
                },
            ],
            "links": [
                {
                    "id": "edge-a-b",
                    "source": "node-a",
                    "target": "node-b",
                }
            ],
        }

        section = DashboardWindowSection.build(
            WindowTransitionBundle(
                window_id="window-0",
                bone_mode_serialized_name=_OVERVIEW,
                timestamps=(10,),
                graph_layouts_by_timestamp={10: graph_layout},
            ),
            {
                "dynamic-a": "#101010",
                "dynamic-b": "#202020",
            },
        )

        figure = section.graph_cards[0].figure
        edge_trace = figure.data[0]
        node_trace = figure.data[1]
        self.assertEqual(tuple(node_trace.x), (1.25, 8.75))
        self.assertEqual(tuple(node_trace.y), (2.5, 9.5))
        self.assertEqual(tuple(edge_trace.x), (1.25, 8.75, None))
        self.assertEqual(tuple(edge_trace.y), (2.5, 9.5, None))

    def test_builder_api_does_not_accept_canonical_event_or_window_selector(self) -> None:
        self.assertEqual(
            tuple(signature(DashboardWindowSection.build).parameters),
            ("window_bundle", "identity_colors"),
        )

    def test_plotly_div_id_does_not_embed_markup_or_script_closing_sequence(self) -> None:
        unsafe_serialized_name = BoneModeSerializedName(
            '\"><script>attack()</script><span data-value="'
        )
        section = DashboardWindowSection.build(
            WindowTransitionBundle(
                window_id="window-0",
                bone_mode_serialized_name=unsafe_serialized_name,
                timestamps=(10,),
                graph_layouts_by_timestamp={
                    10: _graph_layout("node-10", "dynamic-10", 10.0),
                },
            ),
            {"dynamic-10": "#101010"},
        )

        section_html = section.render()

        self.assertNotIn(str(unsafe_serialized_name), section_html)
        self.assertNotIn("</script><script>", section_html)
        self.assertRegex(section_html, r'id="graph-view-[0-9a-f]{64}"')
        self.assertIn("&lt;script&gt;attack()&lt;/script&gt;", section_html)

    def test_plotly_div_id_preserves_identity_component_boundaries(self) -> None:
        first_section = DashboardWindowSection.build(
            WindowTransitionBundle(
                window_id="a-b",
                bone_mode_serialized_name=BoneModeSerializedName("c"),
                timestamps=(7,),
                graph_layouts_by_timestamp={
                    7: _graph_layout("node-7", "dynamic-7", 7.0),
                },
            ),
            {"dynamic-7": "#777777"},
        )
        second_section = DashboardWindowSection.build(
            WindowTransitionBundle(
                window_id="a",
                bone_mode_serialized_name=BoneModeSerializedName("b-c"),
                timestamps=(7,),
                graph_layouts_by_timestamp={
                    7: _graph_layout("node-7", "dynamic-7", 7.0),
                },
            ),
            {"dynamic-7": "#777777"},
        )

        first_id = re.search(
            r'id="(graph-view-[0-9a-f]{64})"',
            first_section.render(),
        )
        second_id = re.search(
            r'id="(graph-view-[0-9a-f]{64})"',
            second_section.render(),
        )

        self.assertIsNotNone(first_id)
        self.assertIsNotNone(second_id)
        self.assertNotEqual(first_id.group(1), second_id.group(1))


def _graph_layout(
    node_id: str,
    dynamic_community_id: str,
    coordinate: float,
) -> dict:
    return {
        "nodes": [
            {
                "id": node_id,
                "x": coordinate,
                "y": coordinate + 1.0,
                "communityId": f"community-{node_id}",
                "dynamicCommunityId": dynamic_community_id,
                "eventGroupIds": [],
            }
        ],
        "links": [],
    }


if __name__ == "__main__":
    unittest.main()
