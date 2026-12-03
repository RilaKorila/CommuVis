import json
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from dashboard_pipeline.graph.transition_view_model import build_transition_view_model
from dashboard_pipeline.rendering.visualize_alluvial_views import build_sankey_figure
from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import build_event_aware_alluvial_figure
from dashboard_pipeline.dashboard.visualize_dashboard import render_dashboard
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


COMMUNITY_BLOCK_NAME_PREFIX = "community-block:"


class MultiViewPaletteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.identities = [f"dyn-{index:02d}" for index in range(21)]
        self.canonical = self._repeated_identity_graph(self.identities)
        self.model = build_transition_view_model(self.canonical)

    def test_all_views_expose_the_same_identity_keyed_mapping(self) -> None:
        graph_data = self._graph_projection(self.identities, timestamp=0)
        graph_mapping = self._graph_identity_colors(
            build_graph_view(graph_data, self.model.identity_colors).data
        )
        sankey_mapping = self._sankey_identity_colors(
            build_sankey_figure(self.canonical).data
        )
        bezier_mapping = self._bezier_identity_colors(
            build_event_aware_alluvial_figure(self.canonical).layout.shapes
        )

        self.assertEqual(graph_mapping, self.model.identity_colors)
        self.assertEqual(sankey_mapping, self.model.identity_colors)
        self.assertEqual(bezier_mapping, self.model.identity_colors)
        self.assertEqual(len(set(self.model.identity_colors.values())), len(self.identities))

    def test_repeated_timestamp_blocks_keep_one_unique_color_per_identity(self) -> None:
        sankey_mapping = self._sankey_identity_colors(
            build_sankey_figure(self.canonical).data
        )
        bezier_mapping = self._bezier_identity_colors(
            build_event_aware_alluvial_figure(self.canonical).layout.shapes
        )
        self.assertEqual(len(sankey_mapping), len(self.identities))
        self.assertEqual(len(bezier_mapping), len(self.identities))
        self.assertEqual(len(set(sankey_mapping.values())), len(self.identities))
        self.assertEqual(len(set(bezier_mapping.values())), len(self.identities))

    def test_bezier_block_names_losslessly_encode_object_safe_unique_keys(self) -> None:
        identities = ['dyn:comma,quote"雪', 'dyn,"colon:星']
        canonical = self._repeated_identity_graph(identities)
        expected_keys: list[dict] = []
        for community in canonical["communities"]:
            timestamp = community["timestamp"]
            index = identities.index(community["dynamicCommunityId"])
            old_community_id = community["communityId"]
            new_community_id = f'community:{timestamp},{index}"雪'
            for transition in canonical["transitions"]:
                if (
                    transition["sourceTimestamp"] == timestamp
                    and transition["sourceCommunityId"] == old_community_id
                ):
                    transition["sourceCommunityId"] = new_community_id
                if (
                    transition["targetTimestamp"] == timestamp
                    and transition["targetCommunityId"] == old_community_id
                ):
                    transition["targetCommunityId"] = new_community_id
            community["communityId"] = new_community_id
            expected_keys.append({
                "timestamp": timestamp,
                "communityId": new_community_id,
                "dynamicCommunityId": community["dynamicCommunityId"],
            })

        figure = build_event_aware_alluvial_figure(canonical)
        shapes = list(figure.layout.shapes)
        decoded_keys = [self._bezier_block_key(shape) for shape in shapes]
        serialized_names = [self._field(shape, "name") for shape in shapes]

        self.assertCountEqual(decoded_keys, expected_keys)
        self.assertEqual(len(serialized_names), len(set(serialized_names)))
        self.assertEqual(
            Counter(key["dynamicCommunityId"] for key in decoded_keys),
            Counter({identity: 2 for identity in identities}),
        )
        self.assertTrue(all(
            name == COMMUNITY_BLOCK_NAME_PREFIX + json.dumps(
                key, ensure_ascii=False, separators=(",", ":"), sort_keys=True
            )
            for name, key in zip(serialized_names, decoded_keys)
        ))
        self.assertEqual(
            self._bezier_identity_colors(shapes),
            self._bezier_identity_colors(reversed(shapes)),
        )
        self.assertEqual(
            self._bezier_identity_colors(shapes),
            build_transition_view_model(canonical).identity_colors,
        )
        self.assertFalse(bool(figure.layout.showlegend))
        self.assertTrue(all(not bool(self._field(shape, "showlegend")) for shape in shapes))

    def test_dashboard_alluvial_and_graph_use_the_same_identity_key_contract(self) -> None:
        with tempfile.TemporaryDirectory(prefix="identity-dashboard-") as temporary_directory:
            pipeline_root = Path(temporary_directory) / "pipeline"
            self._write_pipeline_bundle(pipeline_root)
            dashboard_path = render_dashboard(
                pipeline_root, "overview", Path(temporary_directory) / "dashboard.html", plotly_js="cdn"
            )
            figures = self._plotly_figures(dashboard_path.read_text(encoding="utf-8"))

        _, alluvial_layout = figures["alluvial-view"]
        dashboard_alluvial_mapping = self._bezier_identity_colors(
            alluvial_layout["shapes"]
        )
        dashboard_graph_mapping: dict[str, str] = {}
        for div_id, (data, _) in figures.items():
            if div_id == "alluvial-view":
                continue
            self._merge_mapping(
                dashboard_graph_mapping,
                self._graph_identity_colors(data),
            )
        self.assertEqual(dashboard_alluvial_mapping, self.model.identity_colors)
        self.assertEqual(dashboard_graph_mapping, self.model.identity_colors)

    @staticmethod
    def _repeated_identity_graph(identities: list[str]) -> dict:
        timestamps = [0, 1]
        communities = [
            {
                "timestamp": timestamp,
                "communityId": f"c{timestamp}-{index:02d}",
                "dynamicCommunityId": identity,
                "nodeIds": [f"n{index:02d}"],
                "size": 1,
            }
            for timestamp in timestamps
            for index, identity in enumerate(identities)
        ]
        transitions = [
            {
                "transitionId": f"transition:0:c0-{index:02d}->1:c1-{index:02d}",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": f"c0-{index:02d}",
                "targetCommunityId": f"c1-{index:02d}",
                "overlapCount": 1,
                "sourceInclusion": 1.0,
                "targetInclusion": 1.0,
                "jaccard": 1.0,
                "nodeIds": [f"n{index:02d}"],
                "eventGroupIds": [],
            }
            for index in range(len(identities))
        ]
        return {
            "timestamps": timestamps,
            "communities": communities,
            "transitions": transitions,
            "events": [],
            "metadata": {
                "communityIdScope": "timestamp-local",
                "dynamicCommunityIdAvailable": True,
                "eventClassificationBasis": "accepted_transition_edges",
                "birthDeathSemantics": "no_accepted_edge_after_transition_policy",
                "transitionEdgePolicy": {
                    "minOverlapCount": 1,
                    "minDirectionalInclusion": 0.0,
                    "directionalInclusionMode": "source_or_target",
                    "minJaccard": None,
                    "jaccardMode": "confidence_only",
                },
            },
        }

    @staticmethod
    def _graph_projection(identities: list[str], timestamp: int) -> dict:
        return {
            "nodes": [
                {
                    "id": f"n{index:02d}",
                    "x": index,
                    "y": timestamp,
                    "metanodeId": f"c{timestamp}-{index:02d}",
                    "communityId": f"c{timestamp}-{index:02d}",
                    "dynamicCommunityId": identity,
                    "eventGroupIds": [],
                }
                for index, identity in enumerate(identities)
            ],
            "links": [],
        }

    def _write_pipeline_bundle(self, pipeline_root: Path) -> None:
        pipeline_root.mkdir()
        (pipeline_root / "community-transition-graph.json").write_text(
            json.dumps(self.canonical), encoding="utf-8"
        )
        (pipeline_root / "window-manifest.json").write_text(json.dumps({
            "boneModes": ["overview"],
            "windows": [{
                "windowId": "window-0",
                "startIndex": 0,
                "timestamps": self.canonical["timestamps"],
                "containedEventGroupIds": [],
                "layoutPaths": {"overview": "windows/window-0/overview"},
            }],
        }), encoding="utf-8")
        layout_directory = pipeline_root / "windows" / "window-0" / "overview"
        layout_directory.mkdir(parents=True)
        for timestamp in self.canonical["timestamps"]:
            projection = self._graph_projection(self.identities, timestamp)
            (layout_directory / f"graph-{timestamp}.json").write_text(
                json.dumps(projection), encoding="utf-8"
            )

    def _graph_identity_colors(self, traces) -> dict[str, str]:
        node_trace = next(
            trace for trace in traces
            if self._field(self._field(trace, "meta"), "kind") == "graph-nodes"
        )
        mapping: dict[str, str] = {}
        for metadata, color in zip(
            self._field(node_trace, "customdata"),
            self._field(self._field(node_trace, "marker"), "color"),
        ):
            self._record_color(mapping, metadata["dynamicCommunityId"], color)
        return mapping

    def _sankey_identity_colors(self, traces) -> dict[str, str]:
        sankey_trace = next(
            trace for trace in traces
            if self._field(self._field(trace, "meta"), "kind") == "alluvial-sankey"
        )
        node = self._field(sankey_trace, "node")
        mapping: dict[str, str] = {}
        for metadata, color in zip(
            self._field(node, "customdata"), self._field(node, "color")
        ):
            self._record_color(mapping, metadata["dynamicCommunityId"], color)
        return mapping

    def _bezier_identity_colors(self, shapes) -> dict[str, str]:
        mapping: dict[str, str] = {}
        for shape in shapes:
            block_key = self._bezier_block_key(shape)
            self._record_color(
                mapping,
                block_key["dynamicCommunityId"],
                self._field(shape, "fillcolor"),
            )
        return mapping

    def _bezier_block_key(self, shape) -> dict:
        name = self._field(shape, "name")
        self.assertIsInstance(name, str)
        self.assertTrue(name.startswith(COMMUNITY_BLOCK_NAME_PREFIX))
        block_key = json.loads(name.removeprefix(COMMUNITY_BLOCK_NAME_PREFIX))
        self.assertEqual(
            set(block_key), {"timestamp", "communityId", "dynamicCommunityId"}
        )
        return block_key

    @staticmethod
    def _field(value, name: str):
        if isinstance(value, dict):
            return value[name]
        return getattr(value, name)

    def _record_color(self, mapping: dict[str, str], identity: str, color: str) -> None:
        if identity in mapping:
            self.assertEqual(mapping[identity], color)
        else:
            mapping[identity] = color

    def _merge_mapping(self, target: dict[str, str], source: dict[str, str]) -> None:
        for identity, color in source.items():
            self._record_color(target, identity, color)

    @staticmethod
    def _plotly_figures(html: str) -> dict[str, tuple[list, dict]]:
        figures: dict[str, tuple[list, dict]] = {}
        decoder = json.JSONDecoder()
        pattern = re.compile(r"Plotly\.newPlot\(\s*(\"[^\"]+\")\s*,")
        for match in pattern.finditer(html):
            div_id = json.loads(match.group(1))
            data_start = match.end()
            while html[data_start] in " \t\r\n":
                data_start += 1
            data, data_end = decoder.raw_decode(html, data_start)
            layout_start = data_end
            while html[layout_start] in " \t\r\n,":
                layout_start += 1
            layout, _ = decoder.raw_decode(html, layout_start)
            figures[div_id] = (data, layout)
        return figures


if __name__ == "__main__":
    unittest.main()
