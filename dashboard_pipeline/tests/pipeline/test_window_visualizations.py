import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard_pipeline.pipeline.canonical_transition_io import validate_transition_graph
from dashboard_pipeline.pipeline.generate_window_visualizations import generate_window_visualizations
from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph


class WindowVisualizationPipelineTest(unittest.TestCase):
    def test_all_windows_use_isolated_namespaces_and_each_alluvial_file_is_generated(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pipeline_root = root / "layout"
            output_root = root / "visualizations"
            pipeline_root.mkdir()
            graph = copied_graph()
            self._write_json(pipeline_root / "community-transition-graph.json", graph)
            manifest = self._write_two_window_manifest(pipeline_root)
            for entry in manifest["windows"]:
                for mode in manifest["boneModes"]:
                    projection_directory = pipeline_root / entry["layoutPaths"][mode]
                    projection_directory.mkdir(parents=True)
                    timestamp = entry["timestamps"][0]
                    self._write_projection(projection_directory / f"graph-{timestamp}.json", graph, timestamp)
                    self._write_global_debug_artifacts(projection_directory)

            result = generate_window_visualizations(pipeline_root, output_root, plotly_js="cdn")

            expected_relative_namespaces = {
                Path("windows/window-index-0__range-0-0/overview"),
                Path("windows/window-index-0__range-0-0/long-lived"),
                Path("windows/window-index-1__range-1-1/overview"),
                Path("windows/window-index-1__range-1-1/long-lived"),
            }
            self.assertEqual(
                {path.parent.relative_to(output_root / "graph-view") for path in result.graph_view_paths},
                expected_relative_namespaces,
            )
            self.assertEqual(
                {path.parent.relative_to(output_root / "conductance") for path in result.conductance_paths},
                expected_relative_namespaces,
            )
            self.assertEqual(
                {path.parent.relative_to(output_root / "global-debug") for path in result.global_debug_paths},
                expected_relative_namespaces,
            )
            self.assertEqual(
                tuple(path.relative_to(output_root) for path in result.alluvial_paths),
                (
                    Path("alluvial/alluvial_view.html"),
                    Path("alluvial/alluvial_view_bezier.html"),
                ),
            )
            self.assertEqual(len(result.graph_view_paths), 4)
            self.assertEqual(len(result.conductance_paths), 8)
            self.assertEqual(len(result.global_debug_paths), 8)
            self.assertEqual(
                tuple(path.relative_to(output_root) for path in result.bone_mode_comparison_paths),
                (
                    Path(
                        "bone-mode-comparison/windows/window-index-0__range-0-0/"
                        "bone-mode-layout-comparison.html"
                    ),
                    Path(
                        "bone-mode-comparison/windows/window-index-1__range-1-1/"
                        "bone-mode-layout-comparison.html"
                    ),
                ),
            )
            self.assertTrue(all(path.is_file() for path in result.graph_view_paths))
            self.assertTrue(all(path.is_file() for path in result.conductance_paths))
            self.assertTrue(all(path.is_file() for path in result.global_debug_paths))
            self.assertTrue(all(path.is_file() for path in result.alluvial_paths))
            self.assertTrue(all(path.is_file() for path in result.bone_mode_comparison_paths))

            for entry in manifest["windows"]:
                timestamp = entry["timestamps"][0]
                for mode in manifest["boneModes"]:
                    conductance_csv = (
                        output_root
                        / "conductance"
                        / entry["layoutPaths"][mode]
                        / "conductance_by_timestamp.csv"
                    )
                    with conductance_csv.open(encoding="utf-8") as source:
                        self.assertEqual([int(row["timestamp"]) for row in csv.DictReader(source)], [timestamp])

            self.assertEqual(
                tuple(path.relative_to(output_root) for path in result.optimization_metrics_plot_paths),
                (
                    Path("optimization-metrics/overview/layout-optimization-metrics.html"),
                    Path("optimization-metrics/long-lived/layout-optimization-metrics.html"),
                ),
            )
            self.assertTrue(all(path.is_file() for path in result.optimization_metrics_plot_paths))

    def test_canonical_graph_is_loaded_once_for_all_window_projection_validations(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pipeline_root = root / "layout"
            pipeline_root.mkdir()
            graph = copied_graph()
            self._write_json(pipeline_root / "community-transition-graph.json", graph)
            manifest = self._write_two_window_manifest(pipeline_root)
            for entry in manifest["windows"]:
                for mode in manifest["boneModes"]:
                    projection_directory = pipeline_root / entry["layoutPaths"][mode]
                    projection_directory.mkdir(parents=True)
                    timestamp = entry["timestamps"][0]
                    self._write_projection(projection_directory / f"graph-{timestamp}.json", graph, timestamp)
                    self._write_global_debug_artifacts(projection_directory)

            with patch(
                "dashboard_pipeline.pipeline.canonical_transition_io.validate_transition_graph",
                wraps=validate_transition_graph,
            ) as validate_canonical_graph:
                generate_window_visualizations(
                    pipeline_root,
                    root / "visualizations",
                    plotly_js="cdn",
                )

            self.assertEqual(validate_canonical_graph.call_count, 1)

    def test_failure_identifies_the_explicit_window_and_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            pipeline_root = Path(temporary) / "layout"
            pipeline_root.mkdir()
            graph = copied_graph()
            self._write_json(pipeline_root / "community-transition-graph.json", graph)
            manifest = self._write_two_window_manifest(pipeline_root)
            first_entry = manifest["windows"][0]
            projection_directory = pipeline_root / first_entry["layoutPaths"]["overview"]
            projection_directory.mkdir(parents=True)
            self._write_projection(projection_directory / "graph-0.json", graph, 0)

            with self.assertRaisesRegex(
                RuntimeError,
                r"window window-index-0__range-0-0 mode overview",
            ):
                generate_window_visualizations(pipeline_root, Path(temporary) / "visualizations", "cdn")

    @staticmethod
    def _write_two_window_manifest(pipeline_root: Path) -> dict:
        manifest = {
            "boneModes": ["overview", "long-lived"],
            "windows": [
                {
                    "windowId": "window-index-0__range-0-0",
                    "startIndex": 0,
                    "timestamps": [0],
                    "containedEventGroupIds": [],
                    "layoutPaths": {
                        "overview": "windows/window-index-0__range-0-0/overview",
                        "long-lived": "windows/window-index-0__range-0-0/long-lived",
                    },
                },
                {
                    "windowId": "window-index-1__range-1-1",
                    "startIndex": 1,
                    "timestamps": [1],
                    "containedEventGroupIds": [],
                    "layoutPaths": {
                        "overview": "windows/window-index-1__range-1-1/overview",
                        "long-lived": "windows/window-index-1__range-1-1/long-lived",
                    },
                },
            ],
        }
        WindowVisualizationPipelineTest._write_json(pipeline_root / "window-manifest.json", manifest)
        for mode in manifest["boneModes"]:
            metrics_directory = pipeline_root / "optimization-metrics" / mode
            metrics_directory.mkdir(parents=True)
            (metrics_directory / "layout-optimization-metrics.csv").write_text(
                "window_id,iteration,stress,crossing_loss,overlap_penalty,angular_loss,"
                "edge_length_deviation,transition_displacement,total_loss\n"
                "window-index-0__range-0-0,0,1,2,3,4,5,6,7\n"
                "window-index-1__range-1-1,0,1,2,3,4,5,6,7\n",
                encoding="utf-8",
            )
        return manifest

    @staticmethod
    def _write_projection(path: Path, graph: dict, timestamp: int) -> None:
        community = next(item for item in graph["communities"] if item["timestamp"] == timestamp)
        nodes = [
            {
                "id": node_id,
                "x": float(index),
                "y": float(timestamp),
                "metanodeId": community["communityId"],
                "communityId": community["communityId"],
                "dynamicCommunityId": community["dynamicCommunityId"],
                "eventGroupIds": [],
            }
            for index, node_id in enumerate(community["nodeIds"])
        ]
        WindowVisualizationPipelineTest._write_json(path, {"nodes": nodes, "links": []})

    @staticmethod
    def _write_global_debug_artifacts(directory: Path) -> None:
        payload = {"nodes": [], "structural_links": [], "transition_links": []}
        WindowVisualizationPipelineTest._write_json(directory / "graph-global-before.json", payload)
        WindowVisualizationPipelineTest._write_json(directory / "graph-global-after.json", payload)

    @staticmethod
    def _write_json(path: Path, payload: object) -> None:
        path.write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
