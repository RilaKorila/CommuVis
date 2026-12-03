import json
from hashlib import sha256
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard_pipeline.dashboard.dashboard_window_artifact_adapter import GraphViewWindowArtifactSourceAdapter
from dashboard_pipeline.dashboard.dashboard_window_artifact_source import (
    InMemoryDashboardWindowArtifactSource,
    WindowTransitionBundle,
)
from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowCatalogEntry,
    WindowLayoutCatalog,
)
from dashboard_pipeline.tests.helpers.graph_fixtures import copied_graph
from dashboard_pipeline.dashboard.visualize_dashboard import main, render_dashboard


class DashboardCompositionApiTest(unittest.TestCase):
    def test_rejects_unknown_mode_before_pipeline_artifact_loading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory)
            _write_manifest(pipeline_root)

            with patch(
                "dashboard_pipeline.dashboard.visualize_dashboard._render_pipeline_dashboard"
            ) as render_pipeline_dashboard:
                with self.assertRaisesRegex(ValueError, "manifestに存在しないmode"):
                    render_dashboard(
                        pipeline_root,
                        "missing-mode",
                        pipeline_root / "dashboard.html",
                        "inline",
                    )

            render_pipeline_dashboard.assert_not_called()

    def test_passes_explicit_manifest_mode_to_pipeline_composer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory) / "pipeline"
            output_html = Path(temporary_directory) / "dashboard.html"
            _write_manifest(pipeline_root)

            with patch(
                "dashboard_pipeline.dashboard.visualize_dashboard._render_pipeline_dashboard",
                return_value=output_html,
            ) as render_pipeline_dashboard:
                actual_output = render_dashboard(
                    pipeline_root,
                    "overview",
                    output_html,
                    "inline",
                )

            self.assertEqual(actual_output, output_html)
            self.assertEqual(render_pipeline_dashboard.call_args.args[0], pipeline_root)
            self.assertEqual(
                str(render_pipeline_dashboard.call_args.args[2]), "overview"
            )
            self.assertEqual(render_pipeline_dashboard.call_args.args[3], output_html)

    def test_rejects_output_inside_pipeline_root_without_changing_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory)
            _write_manifest(pipeline_root)
            canonical_graph_path = pipeline_root / "community-transition-graph.json"
            canonical_graph_path.write_text("canonical artifact", encoding="utf-8")

            with patch(
                "dashboard_pipeline.dashboard.visualize_dashboard._render_pipeline_dashboard"
            ) as render_pipeline_dashboard:
                with self.assertRaisesRegex(ValueError, "pipeline root外"):
                    render_dashboard(
                        pipeline_root,
                        "overview",
                        canonical_graph_path,
                        "inline",
                    )

            self.assertEqual(
                canonical_graph_path.read_text(encoding="utf-8"), "canonical artifact"
            )
            render_pipeline_dashboard.assert_not_called()

    def test_cli_requires_mode_and_output_html(self) -> None:
        with patch("sys.argv", ["dashboard_pipeline.dashboard.visualize_dashboard", "/pipeline"]):
            with self.assertRaises(SystemExit) as error:
                main()

        self.assertEqual(error.exception.code, 2)

    def test_composes_one_canonical_alluvial_and_manifest_ordered_hidden_sections(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory)
            output_html = pipeline_root / "dashboard.html"
            overview = BoneModeSerializedName("overview")
            catalog = WindowLayoutCatalog(
                bone_mode_serialized_names=(overview,),
                windows=(
                    WindowCatalogEntry(
                        window_id="window-0",
                        start_index=0,
                        timestamps=(0,),
                        contained_event_group_ids=(),
                        layout_paths={overview: "windows/window-0/overview"},
                    ),
                    WindowCatalogEntry(
                        window_id="window-1",
                        start_index=1,
                        timestamps=(1,),
                        contained_event_group_ids=(),
                        layout_paths={overview: "windows/window-1/overview"},
                    ),
                ),
            )
            source = InMemoryDashboardWindowArtifactSource(
                copied_graph(),
                (
                    _window_bundle("window-0", overview, 0, "c0"),
                    _window_bundle("window-1", overview, 1, "c1"),
                ),
            )

            with patch(
                "dashboard_pipeline.dashboard.visualize_dashboard.GraphViewWindowArtifactSourceAdapter",
                return_value=source,
            ):
                from dashboard_pipeline.dashboard.visualize_dashboard import _render_pipeline_dashboard

                _render_pipeline_dashboard(
                    pipeline_root, catalog, overview, output_html, "inline"
                )

            html = output_html.read_text(encoding="utf-8")
            self.assertEqual(html.count('id="alluvial-view"'), 1)
            self.assertNotIn("Canonical input:", html)
            self.assertNotIn('<p class="panel-note">canonical graph</p>', html)
            self.assertNotIn('<p class="panel-note">', html)
            self.assertNotIn("Alluvial Viewのtimestampラベル", html)
            self.assertIn(".page-title { margin:0 0 24px; font-size:28px; }", html)
            self.assertNotIn("birth/death = policy適用後", html)
            self.assertLess(
                html.index('data-window-id="window-0"'),
                html.index('data-window-id="window-1"'),
            )
            self.assertIn(
                '<section class="dashboard-window-section" hidden data-window-id="window-0"',
                html,
            )
            self.assertIn(
                '<section class="dashboard-window-section" hidden data-window-id="window-1"',
                html,
            )

    def test_generates_offline_multiple_window_dashboard_without_changing_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory) / "pipeline"
            _write_multiple_window_pipeline_fixture(pipeline_root)
            input_digest_by_path = _file_digest_by_relative_path(pipeline_root)
            output_html = Path(temporary_directory) / "dashboard.html"
            recording_source = _RecordingArtifactSource(pipeline_root)

            with patch(
                "dashboard_pipeline.dashboard.visualize_dashboard.GraphViewWindowArtifactSourceAdapter",
                return_value=recording_source,
            ):
                actual_output = render_dashboard(
                    pipeline_root, "overview", output_html, "inline"
                )

            html = actual_output.read_text(encoding="utf-8")
            self.assertEqual(actual_output, output_html)
            self.assertEqual(recording_source.canonical_graph_load_count, 1)
            self.assertEqual(
                recording_source.window_bundle_requests,
                [("window-0", "overview"), ("window-1", "overview")],
            )
            self.assertLess(
                html.index('data-window-id="window-0"'),
                html.index('data-window-id="window-1"'),
            )
            self.assertIn('data-mode="overview"', html)
            self.assertIn("overflow-x:auto", html)
            self.assertIn("flex-wrap:nowrap", html)
            self.assertNotIn("scroll-snap-type", html)
            self.assertNotIn("scroll-snap-align", html)
            self.assertIn("height:460px !important", html)
            self.assertNotIn('<script src="https://cdn.plot.ly', html)
            self.assertIn("plotly.js", html)
            self.assertEqual(
                _file_digest_by_relative_path(pipeline_root), input_digest_by_path
            )

    def test_cli_rejects_unknown_manifest_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pipeline_root = Path(temporary_directory)
            _write_manifest(pipeline_root)

            with patch(
                "sys.argv",
                [
                    "dashboard_pipeline.dashboard.visualize_dashboard",
                    str(pipeline_root),
                    "--mode",
                    "unknown",
                    "--output-html",
                    str(pipeline_root / "dashboard.html"),
                ],
            ):
                with self.assertRaisesRegex(ValueError, "manifestに存在しないmode"):
                    main()


def _window_bundle(
    window_id: str,
    mode: BoneModeSerializedName,
    timestamp: int,
    community_id: str,
) -> WindowTransitionBundle:
    return WindowTransitionBundle(
        window_id=window_id,
        bone_mode_serialized_name=mode,
        timestamps=(timestamp,),
        graph_layouts_by_timestamp={
            timestamp: {
                "nodes": [
                    {
                        "id": "n1",
                        "x": 0,
                        "y": 0,
                        "metanodeId": community_id,
                        "communityId": community_id,
                        "dynamicCommunityId": "dyn-0",
                        "eventGroupIds": [],
                    }
                ],
                "links": [],
            }
        },
    )


def _write_manifest(pipeline_root: Path) -> None:
    pipeline_root.mkdir(exist_ok=True)
    (pipeline_root / "window-manifest.json").write_text(
        json.dumps(
            {
                "boneModes": ["overview"],
                "windows": [
                    {
                        "windowId": "window-0",
                        "startIndex": 0,
                        "timestamps": [0],
                        "containedEventGroupIds": [],
                        "layoutPaths": {"overview": "windows/window-0/overview"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


class _RecordingArtifactSource:
    """Dashboard test source that records calls to the production artifact adapter."""

    def __init__(self, pipeline_root: Path) -> None:
        from dashboard_pipeline.dashboard.dashboard_window_manifest import load_window_manifest

        self._delegate = GraphViewWindowArtifactSourceAdapter(
            pipeline_root,
            load_window_manifest(pipeline_root),
        )
        self.canonical_graph_load_count = 0
        self.window_bundle_requests: list[tuple[str, str]] = []

    def load_canonical_graph(self) -> dict:
        self.canonical_graph_load_count += 1
        return self._delegate.load_canonical_graph()

    def load_window_bundle(
        self,
        window_id: str,
        bone_mode_serialized_name: BoneModeSerializedName,
    ) -> WindowTransitionBundle:
        self.window_bundle_requests.append((window_id, str(bone_mode_serialized_name)))
        return self._delegate.load_window_bundle(window_id, bone_mode_serialized_name)


def _write_multiple_window_pipeline_fixture(pipeline_root: Path) -> None:
    pipeline_root.mkdir()
    canonical_graph = copied_graph()
    canonical_graph["timestamps"] = [0, 1, 2]
    canonical_graph["communities"] = [
        {
            "timestamp": timestamp,
            "communityId": f"c{timestamp}",
            "dynamicCommunityId": "dyn-0",
            "nodeIds": ["n1", "n2"],
            "size": 2,
        }
        for timestamp in canonical_graph["timestamps"]
    ]
    canonical_graph["transitions"] = [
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
        for timestamp in (0, 1)
    ]
    (pipeline_root / "community-transition-graph.json").write_text(
        json.dumps(canonical_graph), encoding="utf-8"
    )
    windows = (("window-0", 0, (0, 1)), ("window-1", 1, (1, 2)))
    (pipeline_root / "window-manifest.json").write_text(
        json.dumps(
            {
                "boneModes": ["overview"],
                "windows": [
                    {
                        "windowId": window_id,
                        "startIndex": start_index,
                        "timestamps": list(timestamps),
                        "containedEventGroupIds": [],
                        "layoutPaths": {
                            "overview": f"windows/{window_id}/overview"
                        },
                    }
                    for window_id, start_index, timestamps in windows
                ],
            }
        ),
        encoding="utf-8",
    )
    for window_id, _, timestamps in windows:
        layout_directory = pipeline_root / "windows" / window_id / "overview"
        layout_directory.mkdir(parents=True)
        for timestamp in timestamps:
            projection = {
                "nodes": [
                    {
                        "id": node_id,
                        "x": index,
                        "y": timestamp,
                        "metanodeId": f"c{timestamp}",
                        "communityId": f"c{timestamp}",
                        "dynamicCommunityId": "dyn-0",
                        "eventGroupIds": [],
                    }
                    for index, node_id in enumerate(("n1", "n2"))
                ],
                "links": [{"id": f"edge-{timestamp}", "source": "n1", "target": "n2"}],
            }
            (layout_directory / f"graph-{timestamp}.json").write_text(
                json.dumps(projection), encoding="utf-8"
            )


def _file_digest_by_relative_path(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


if __name__ == "__main__":
    unittest.main()
