import json
import tempfile
import unittest
from pathlib import Path

from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph, split_graph
from dashboard_pipeline.rendering.visualize_bone_mode_layout_comparison import (
    build_pair_metric_series,
    build_global_layout_figure,
    calculate_timestamp_difference,
    calculate_mode_timestamp_metrics,
    event_participant_community_ids_by_timestamp,
    normalize_positions,
    render_bone_mode_layout_comparison,
    resolve_window_mode_directories,
    selected_bone_dynamic_ids,
    _json_for_script_element,
)


class BoneModeLayoutComparisonTest(unittest.TestCase):
    def test_resolve_window_mode_directories_uses_manifest_mode_order_and_explicit_window(self) -> None:
        pipeline_root = Path("/pipeline")
        manifest = {
            "boneModes": ["overview", "long-lived"],
            "windows": [{
                "windowId": "window-0",
                "layoutPaths": {
                    "overview": "windows/window-0/overview",
                    "long-lived": "windows/window-0/long-lived",
                },
            }],
        }

        window, mode_directories = resolve_window_mode_directories(pipeline_root, manifest, "window-0")

        self.assertEqual(window["windowId"], "window-0")
        self.assertEqual(list(mode_directories), ["overview", "long-lived"])
        self.assertEqual(mode_directories["long-lived"], pipeline_root / "windows/window-0/long-lived")

    def test_resolve_window_mode_directories_rejects_unknown_window_or_single_mode(self) -> None:
        pipeline_root = Path("/pipeline")
        manifest = {
            "boneModes": ["overview"],
            "windows": [{
                "windowId": "window-0",
                "layoutPaths": {"overview": "windows/window-0/overview"},
            }],
        }

        with self.assertRaisesRegex(ValueError, "window IDがありません"):
            resolve_window_mode_directories(pipeline_root, manifest, "window-missing")
        with self.assertRaisesRegex(ValueError, "2種類以上"):
            resolve_window_mode_directories(pipeline_root, manifest, "window-0")

    def test_normalize_positions_handles_degenerate_axis(self) -> None:
        positions = normalize_positions([
            {"id": "a", "x": 10, "y": 1},
            {"id": "b", "x": 10, "y": 3},
        ])

        self.assertEqual(positions["a"], (0.5, 0.0))
        self.assertEqual(positions["b"], (0.5, 1.0))

    def test_calculate_timestamp_difference_reports_counts_and_displacement(self) -> None:
        baseline_graph = {
            "nodes": [
                {"id": "a", "x": 0, "y": 0},
                {"id": "b", "x": 10, "y": 0},
            ]
        }
        compare_graph = {
            "nodes": [
                {"id": "a", "x": 0, "y": 0},
                {"id": "c", "x": 10, "y": 0},
            ]
        }

        difference = calculate_timestamp_difference(baseline_graph, compare_graph)

        self.assertEqual(difference["sharedNodeCount"], 1)
        self.assertEqual(difference["baselineOnlyNodeCount"], 1)
        self.assertEqual(difference["compareOnlyNodeCount"], 1)
        self.assertEqual(difference["nodeDisplacements"][0]["nodeId"], "a")
        self.assertEqual(difference["meanDisplacement"], 0.0)
        self.assertEqual(difference["maxDisplacement"], 0.0)

    def test_event_participant_ids_and_coverage_are_timestamp_scoped_with_zero_for_empty(self) -> None:
        transition_graph = {
            "timestamps": [0, 1, 2],
            "communities": [
                {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "dyn-a"},
                {"timestamp": 0, "communityId": "b", "dynamicCommunityId": "dyn-b"},
                {"timestamp": 1, "communityId": "c", "dynamicCommunityId": "dyn-c"},
                {"timestamp": 2, "communityId": "d", "dynamicCommunityId": "dyn-d"},
            ],
            "events": [
                {
                    "sourceTimestamp": 0,
                    "targetTimestamp": 1,
                    "sourceCommunityIds": ["a", "b"],
                    "targetCommunityIds": ["c"],
                }
            ],
        }

        participants = event_participant_community_ids_by_timestamp(transition_graph)
        metrics = calculate_mode_timestamp_metrics(transition_graph, {"dyn-a", "dyn-c"}, [0, 1, 2])

        self.assertEqual(participants, {0: {"a", "b"}, 1: {"c"}, 2: set()})
        self.assertEqual(metrics["eventParticipantCoverage"][0], {
            "timestamp": 0, "value": 0.5, "coveredCount": 1, "totalCount": 2,
        })
        self.assertEqual(metrics["eventParticipantCoverage"][1]["value"], 1.0)
        self.assertEqual(metrics["eventParticipantCoverage"][2], {
            "timestamp": 2, "value": 0.0, "coveredCount": 0, "totalCount": 0,
        })
        self.assertEqual(metrics["boneCommunityCoverage"][0]["value"], 0.5)
        self.assertEqual(metrics["boneCommunityCoverage"][2]["value"], 0.0)

    def test_event_participant_coverage_excludes_events_crossing_the_window_boundary(self) -> None:
        transition_graph = {
            "timestamps": [0, 1, 2],
            "communities": [
                {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "dyn-a"},
                {"timestamp": 1, "communityId": "b", "dynamicCommunityId": "dyn-b"},
                {"timestamp": 1, "communityId": "cross", "dynamicCommunityId": "dyn-cross"},
                {"timestamp": 2, "communityId": "outside", "dynamicCommunityId": "dyn-outside"},
            ],
            "events": [
                {
                    "eventGroupId": "inside",
                    "sourceTimestamp": 0,
                    "targetTimestamp": 1,
                    "sourceCommunityIds": ["a"],
                    "targetCommunityIds": ["b"],
                },
                {
                    "eventGroupId": "crossing",
                    "sourceTimestamp": 1,
                    "targetTimestamp": 2,
                    "sourceCommunityIds": ["cross"],
                    "targetCommunityIds": ["outside"],
                },
            ],
        }

        participants = event_participant_community_ids_by_timestamp(
            transition_graph,
            {"inside"},
        )
        metrics = calculate_mode_timestamp_metrics(
            transition_graph,
            {"dyn-a", "dyn-b"},
            [0, 1],
            {"inside"},
        )

        self.assertEqual(participants, {0: {"a"}, 1: {"b"}, 2: set()})
        self.assertEqual(metrics["eventParticipantCoverage"][1], {
            "timestamp": 1, "value": 1.0, "coveredCount": 1, "totalCount": 1,
        })

    def test_selected_bone_dynamic_ids_come_from_global_layout_nodes(self) -> None:
        self.assertEqual(
            selected_bone_dynamic_ids({"nodes": [{"id": "dyn-2"}, {"id": "dyn-1"}]}),
            {"dyn-1", "dyn-2"},
        )

    def test_build_pair_metric_series_emits_unique_pairs_and_no_stability_metric(self) -> None:
        summaries = {
            "overview": {"long-lived": {"0": {"meanDisplacement": 0.1, "maxDisplacement": 0.2}}},
            "long-lived": {"overview": {"0": {"meanDisplacement": 0.1, "maxDisplacement": 0.2}}},
        }

        series = build_pair_metric_series(summaries, ["overview", "long-lived"], [0])

        self.assertEqual(set(series), {"overview vs long-lived"})
        self.assertEqual(series["overview vs long-lived"]["meanNormalizedDisplacement"], [
            {"timestamp": 0, "value": 0.1}
        ])
        self.assertEqual(series["overview vs long-lived"]["maxNormalizedDisplacement"], [
            {"timestamp": 0, "value": 0.2}
        ])
        self.assertNotIn("layoutStability", series["overview vs long-lived"])

    def test_render_comparison_html_is_dashboard_independent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pipeline_root = root / "step2_window_layout"
            window_id = "window-index-0__range-0-1"
            window_root = pipeline_root / "windows" / window_id
            self._write_mode_fixture(
                window_root / "overview",
                0.0,
                graph_factory=split_graph,
                layout_shape="horizontal",
                global_before_ids=("dyn-before-only",),
                global_after_ids=("dyn-0",),
            )
            self._write_mode_fixture(
                window_root / "long-lived",
                0.0,
                graph_factory=split_graph,
                layout_shape="vertical",
                global_before_ids=("dyn-before-only",),
                global_after_ids=("dyn-1",),
            )
            self._write_mode_fixture(
                window_root / "event-centric",
                0.0,
                graph_factory=split_graph,
                layout_shape="reversed-horizontal",
                global_before_ids=("dyn-before-only",),
                global_after_ids=("dyn-0", "dyn-1"),
            )
            self._write_pipeline_contract(
                pipeline_root,
                window_id,
                ("overview", "long-lived", "event-centric"),
                split_graph,
            )
            output_html = root / "step6_dashboard" / "bone-mode-layout-comparison.html"

            result = render_bone_mode_layout_comparison(
                pipeline_root,
                window_id,
                output_html,
                plotly_js="cdn",
            )
            html = result.read_text(encoding="utf-8")

        self.assertEqual(result, output_html)
        self.assertIn("Bone Mode Layout Comparison", html)
        self.assertIn('id="bone-mode-layout-comparison"', html)
        self.assertIn("overview", html)
        self.assertIn("long-lived", html)
        self.assertIn("event-centric", html)
        self.assertIn("Graph Summary", html)
        self.assertIn('id="event-participant-coverage-chart"', html)
        self.assertIn('id="bone-community-coverage-chart"', html)
        self.assertIn('id="normalized-displacement-chart"', html)
        self.assertIn("Event Participant Coverage", html)
        self.assertIn("Bone Community Coverage", html)
        self.assertIn("Mean / Max Normalized Displacement", html)
        self.assertIn('id="global-graphs"', html)
        self.assertIn('id="timestamp-graphs"', html)
        self.assertIn('createSectionTitle("骨格")', html)
        self.assertIn('createSectionTitle("timestampごとの表示")', html)
        self.assertIn("`global-layout-${layoutPhase}`", html)
        self.assertIn("background:#dbeafe", html)
        self.assertIn(".view-section-title", html)
        self.assertIn("font-size:16px", html)
        self.assertIn(".global-row-title", html)
        self.assertIn(".timestamp-title", html)
        self.assertIn("font-size:14px", html)
        self.assertIn("grid-template-columns:repeat(3", html)
        self.assertNotIn("Difference Summary", html)
        self.assertNotIn("summary-grid", html)
        self.assertNotIn("layout-stability-chart", html)
        self.assertNotIn("Controls", html)
        self.assertNotIn("Top Moved Nodes", html)
        self.assertNotIn("timestamp-select", html)
        self.assertNotIn("baseline-mode-select", html)
        self.assertNotIn("compare-mode-select", html)
        self.assertNotIn("top-moved-nodes", html)
        self.assertNotIn("Dynamic Graph Dashboard", html)
        embedded = self._embedded_data(html)
        self.assertEqual(embedded["timestamps"], [0, 1])
        self.assertIn("metrics", embedded)
        self.assertNotIn("summaries", embedded)
        self.assertEqual(set(embedded["metrics"]["byMode"]), {"overview", "long-lived", "event-centric"})
        self.assertEqual(
            set(embedded["metrics"]["byPair"]),
            {"overview vs long-lived", "overview vs event-centric", "long-lived vs event-centric"},
        )
        self.assertEqual(embedded["metrics"]["byMode"]["overview"], {
            "eventParticipantCoverage": [
                {"timestamp": 0, "value": 1.0, "coveredCount": 1, "totalCount": 1},
                {"timestamp": 1, "value": 0.5, "coveredCount": 1, "totalCount": 2},
            ],
            "boneCommunityCoverage": [
                {"timestamp": 0, "value": 1.0, "coveredCount": 1, "totalCount": 1},
                {"timestamp": 1, "value": 0.5, "coveredCount": 1, "totalCount": 2},
            ],
        })
        self.assertEqual(embedded["metrics"]["byMode"]["long-lived"], {
            "eventParticipantCoverage": [
                {"timestamp": 0, "value": 0.0, "coveredCount": 0, "totalCount": 1},
                {"timestamp": 1, "value": 0.5, "coveredCount": 1, "totalCount": 2},
            ],
            "boneCommunityCoverage": [
                {"timestamp": 0, "value": 0.0, "coveredCount": 0, "totalCount": 1},
                {"timestamp": 1, "value": 0.5, "coveredCount": 1, "totalCount": 2},
            ],
        })
        self.assertEqual(embedded["metrics"]["byMode"]["event-centric"], {
            "eventParticipantCoverage": [
                {"timestamp": 0, "value": 1.0, "coveredCount": 1, "totalCount": 1},
                {"timestamp": 1, "value": 1.0, "coveredCount": 2, "totalCount": 2},
            ],
            "boneCommunityCoverage": [
                {"timestamp": 0, "value": 1.0, "coveredCount": 1, "totalCount": 1},
                {"timestamp": 1, "value": 1.0, "coveredCount": 2, "totalCount": 2},
            ],
        })
        self.assertEqual(
            embedded["metrics"]["byPair"]["overview vs event-centric"],
            {
                "meanNormalizedDisplacement": [{"timestamp": 0, "value": 1.0}, {"timestamp": 1, "value": 1.0}],
                "maxNormalizedDisplacement": [{"timestamp": 0, "value": 1.0}, {"timestamp": 1, "value": 1.0}],
            },
        )
        expected_diagonal_displacement = 2 ** -0.5
        for pair_label in ("overview vs long-lived", "long-lived vs event-centric"):
            for metric_name in ("meanNormalizedDisplacement", "maxNormalizedDisplacement"):
                series = embedded["metrics"]["byPair"][pair_label][metric_name]
                self.assertEqual([point["timestamp"] for point in series], [0, 1])
                for point in series:
                    self.assertAlmostEqual(point["value"], expected_diagonal_displacement)
        self.assertEqual(set(embedded["globalFigures"]), {"overview", "long-lived", "event-centric"})
        self.assertEqual(set(embedded["globalFigures"]["overview"]), {"before", "after"})
        self.assertEqual(
            [node["nodeId"] for node in embedded["globalFigures"]["overview"]["before"]["data"][2]["customdata"]],
            ["dyn-before-only"],
        )
        self.assertEqual(
            [node["nodeId"] for node in embedded["globalFigures"]["overview"]["after"]["data"][2]["customdata"]],
            ["dyn-0"],
        )

    def test_build_global_layout_figure_uses_before_after_skeleton_data(self) -> None:
        figure = build_global_layout_figure(
            {
                "nodes": [
                    {"id": "dyn-0", "x": 0.0, "y": 0.0, "score": 2.0},
                    {"id": "dyn-1", "x": 1.0, "y": 1.0, "score": 4.0},
                ],
                "structural_links": [{"source": "dyn-0", "target": "dyn-1"}],
                "transition_links": [{"source": "dyn-1", "target": "dyn-0"}],
            },
            "overview before",
        )

        payload = figure.to_plotly_json()

        self.assertEqual(payload["layout"]["title"]["text"], "overview before")
        self.assertEqual(len(payload["data"]), 3)
        self.assertEqual(payload["data"][2]["meta"], {"kind": "graph-nodes"})
        self.assertEqual(payload["data"][2]["customdata"][0]["nodeId"], "dyn-0")

    def test_script_json_escapes_dataset_controlled_node_ids(self) -> None:
        malicious_node_id = 'n</script><img src=x onerror="alert(1)">&\u2028'
        payload = {"nodeDisplacements": [{"nodeId": malicious_node_id}]}

        embedded_json = _json_for_script_element(payload)

        self.assertNotIn("</script>", embedded_json.lower())
        self.assertIn("<\\/script>", embedded_json)
        self.assertEqual(json.loads(embedded_json), payload)

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pipeline_root = root / "step2_window_layout"
            window_id = "window-index-0__range-0-1"
            window_root = pipeline_root / "windows" / window_id
            for mode, offset in (("overview", 0.0), ("event-centric", 2.0)):
                self._write_mode_fixture(window_root / mode, offset, node_ids=(malicious_node_id, "safe-node"))
            self._write_pipeline_contract(
                pipeline_root,
                window_id,
                ("overview", "event-centric"),
                copied_graph,
                node_ids=(malicious_node_id, "safe-node"),
            )
            output_html = root / "step6_dashboard" / "bone-mode-layout-comparison.html"

            html = render_bone_mode_layout_comparison(
                pipeline_root,
                window_id,
                output_html,
                plotly_js="cdn",
            ).read_text(encoding="utf-8")

        self.assertNotIn("</script><img", html)
        self.assertNotIn("element.innerHTML", html)
        embedded = self._embedded_data(html)
        graph_nodes = embedded["figures"]["overview"]["0"]["data"][1]["customdata"]
        self.assertIn(malicious_node_id, {node["nodeId"] for node in graph_nodes})

    def _write_mode_fixture(
        self,
        mode_directory: Path,
        offset: float,
        *,
        node_ids: tuple[str, str] = ("n1", "n2"),
        graph_factory=copied_graph,
        layout_shape: str = "horizontal",
        global_before_ids: tuple[str, ...] = ("dyn-0", "dyn-1"),
        global_after_ids: tuple[str, ...] = ("dyn-0", "dyn-1"),
    ) -> None:
        mode_directory.mkdir(parents=True)
        graph = graph_factory()
        replacement_by_original = {"n1": node_ids[0], "n2": node_ids[1]}
        for community in graph["communities"]:
            community["nodeIds"] = [replacement_by_original.get(node_id, node_id) for node_id in community["nodeIds"]]
            community["size"] = len(community["nodeIds"])
        for transition in graph["transitions"]:
            transition["nodeIds"] = [replacement_by_original.get(node_id, node_id) for node_id in transition["nodeIds"]]
        for file_name, selected_ids, position_shift in (
            ("graph-global-before.json", global_before_ids, 0.0),
            ("graph-global-after.json", global_after_ids, 0.5),
        ):
            global_nodes = [
                {"id": dynamic_id, "x": index + position_shift, "y": float(index % 2), "score": index + 1.0}
                for index, dynamic_id in enumerate(selected_ids)
            ]
            global_layout = {
                "nodes": global_nodes,
                "structural_links": [
                    {"source": global_nodes[index]["id"], "target": global_nodes[index + 1]["id"]}
                    for index in range(max(0, len(global_nodes) - 1))
                ],
                "transition_links": [],
            }
            (mode_directory / file_name).write_text(json.dumps(global_layout), encoding="utf-8")

        event_ids_by_community = {}
        for event in graph["events"]:
            for community_id in event["sourceCommunityIds"]:
                event_ids_by_community.setdefault((event["sourceTimestamp"], community_id), set()).add(event["eventGroupId"])
            for community_id in event["targetCommunityIds"]:
                event_ids_by_community.setdefault((event["targetTimestamp"], community_id), set()).add(event["eventGroupId"])

        for timestamp in graph["timestamps"]:
            nodes = []
            for community in graph["communities"]:
                if community["timestamp"] != timestamp:
                    continue
                for node_id in community["nodeIds"]:
                    x, y = self._fixture_position(len(nodes), offset, layout_shape)
                    nodes.append({
                        "id": node_id,
                        "x": x,
                        "y": y,
                        "metanodeId": community["communityId"],
                        "communityId": community["communityId"],
                        "dynamicCommunityId": community["dynamicCommunityId"],
                        "eventGroupIds": sorted(event_ids_by_community.get((timestamp, community["communityId"]), set())),
                    })
            projection = {
                "nodes": nodes,
                "links": [
                    {"id": f"{nodes[index]['id']}--{nodes[index + 1]['id']}", "source": nodes[index]["id"], "target": nodes[index + 1]["id"]}
                    for index in range(max(0, len(nodes) - 1))
                ],
            }
            (mode_directory / f"graph-{timestamp}.json").write_text(
                json.dumps(projection), encoding="utf-8"
            )

    @staticmethod
    def _write_pipeline_contract(
        pipeline_root: Path,
        window_id: str,
        modes: tuple[str, ...],
        graph_factory,
        *,
        node_ids: tuple[str, str] = ("n1", "n2"),
    ) -> None:
        pipeline_root.mkdir(parents=True, exist_ok=True)
        graph = graph_factory()
        replacement_by_original = {"n1": node_ids[0], "n2": node_ids[1]}
        for community in graph["communities"]:
            community["nodeIds"] = [
                replacement_by_original.get(node_id, node_id)
                for node_id in community["nodeIds"]
            ]
            community["size"] = len(community["nodeIds"])
        for transition in graph["transitions"]:
            transition["nodeIds"] = [
                replacement_by_original.get(node_id, node_id)
                for node_id in transition["nodeIds"]
            ]
        (pipeline_root / "community-transition-graph.json").write_text(
            json.dumps(graph), encoding="utf-8"
        )
        manifest = {
            "boneModes": list(modes),
            "windows": [{
                "windowId": window_id,
                "startIndex": 0,
                "timestamps": list(graph["timestamps"]),
                "containedEventGroupIds": sorted(
                    event["eventGroupId"] for event in graph["events"]
                ),
                "layoutPaths": {
                    mode: f"windows/{window_id}/{mode}"
                    for mode in modes
                },
            }],
        }
        (pipeline_root / "window-manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )

    def _fixture_position(self, node_index: int, offset: float, layout_shape: str) -> tuple[float, float]:
        if layout_shape == "horizontal":
            return offset + node_index * 10.0, 0.0
        if layout_shape == "vertical":
            return offset, node_index * 10.0
        if layout_shape == "reversed-horizontal":
            return offset + (1 - node_index) * 10.0, 0.0
        raise ValueError(f"Unknown fixture layout_shape: {layout_shape}")

    def _embedded_data(self, html: str) -> dict:
        marker = '<script type="application/json" id="comparison-data">'
        start = html.index(marker) + len(marker)
        end = html.index("</script>", start)
        return json.loads(html[start:end])


if __name__ == "__main__":
    unittest.main()
