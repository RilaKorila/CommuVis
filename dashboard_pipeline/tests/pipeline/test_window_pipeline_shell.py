import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dashboard_pipeline.dashboard.dashboard_window_manifest import load_window_manifest
from dashboard_pipeline.dashboard.dashboard_window_selector import select_window_for_timestamp
from dashboard_pipeline.dashboard.dashboard_interactions import build_dashboard_interaction_script

class WindowPipelineShellTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repository = Path(__file__).resolve().parents[3]
        self.pipeline_script = (
            self.repository
            / "dashboard_pipeline"
            / "pipeline"
            / "run_tnetwork_to_layout.sh"
        )

    def test_help_and_parser_do_not_expose_legacy_range_or_mode_options(self) -> None:
        help_result = subprocess.run(
            [str(self.pipeline_script), "--help"],
            cwd=self.repository,
            text=True,
            capture_output=True,
            check=False,
        )

        self.assertEqual(help_result.returncode, 0, help_result.stdout + help_result.stderr)
        for legacy_option in ("--bone-mode", "--timestamp-start", "--timestamp-end"):
            self.assertNotIn(legacy_option, help_result.stdout)
            rejected = subprocess.run(
                [str(self.pipeline_script), legacy_option, "0"],
                cwd=self.repository,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(rejected.returncode, 2)
            self.assertIn(f"未知の引数です: {legacy_option}", rejected.stderr)

    def test_kotlin_failure_stops_before_python_and_each_run_gets_a_fresh_root(self) -> None:
        with tempfile.TemporaryDirectory(prefix="window-shell-failure-") as temporary:
            isolated_repository = Path(temporary) / "repository"
            isolated_repository.mkdir()
            isolated_script = (
                isolated_repository
                / "dashboard_pipeline"
                / "pipeline"
                / self.pipeline_script.name
            )
            isolated_script.parent.mkdir(parents=True)
            shutil.copy2(self.pipeline_script, isolated_script)
            input_directory = isolated_repository / "input"
            input_directory.mkdir()
            output_parent = isolated_repository / "outputs"
            kotlin_directory = isolated_repository / "visualizeDynamicGraph"
            kotlin_directory.mkdir()
            fake_gradle = kotlin_directory / "gradlew"
            fake_gradle.write_text("#!/usr/bin/env bash\nexit 17\n", encoding="utf-8")
            fake_gradle.chmod(0o755)
            python_marker = isolated_repository / "python-was-run"
            stub_module = (
                isolated_repository
                / "dashboard_pipeline"
                / "pipeline"
                / "generate_window_visualizations.py"
            )
            stub_module.write_text(
                "from pathlib import Path\nPath('python-was-run').touch()\n",
                encoding="utf-8",
            )
            (isolated_repository / "dashboard_pipeline" / "__init__.py").touch()
            (isolated_repository / "dashboard_pipeline" / "pipeline" / "__init__.py").touch()
            environment = {
                **os.environ,
                "PIPELINE_OUTPUTS_DIR": str(output_parent),
                "PYTHON_BIN": sys.executable,
            }

            results = [
                subprocess.run(
                    [str(isolated_script), "--input-dir", str(input_directory)],
                    cwd=isolated_repository,
                    env=environment,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                for _ in range(2)
            ]

            self.assertTrue(all(result.returncode == 17 for result in results))
            self.assertTrue(all("[3/3]" not in result.stdout for result in results))
            self.assertFalse(python_marker.exists())
            run_roots = tuple(output_parent.glob("pipeline_*"))
            self.assertEqual(len(run_roots), 2)
            self.assertEqual(len({path.name for path in run_roots}), 2)
            self.assertTrue(all(not (path / "step2_window_layout").exists() for path in run_roots))

    def test_real_shell_pipeline_generates_all_manifest_windows(self) -> None:
        with tempfile.TemporaryDirectory(prefix="window-shell-e2e-") as temporary:
            temporary_root = Path(temporary)
            input_directory = temporary_root / "input"
            output_parent = temporary_root / "outputs"
            input_directory.mkdir()
            self._write_six_snapshot_fixture(input_directory)
            environment = {
                **os.environ,
                "PIPELINE_OUTPUTS_DIR": str(output_parent),
                "PYTHON_BIN": sys.executable,
            }

            completed = subprocess.run(
                [
                    str(self.pipeline_script),
                    "--input-dir",
                    str(input_directory),
                    "--min-overlap-count",
                    "1",
                    "--min-directional-inclusion",
                    "0",
                    "--bone-budget",
                    "1",
                ],
                cwd=self.repository,
                env=environment,
                text=True,
                capture_output=True,
                timeout=240,
                check=False,
            )

            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertEqual(completed.stdout.count("[2/3] Run Kotlin window layout generator"), 1)
            self.assertEqual(completed.stdout.count("[3/3] Generate Python visualizations"), 1)
            pipeline_root = self._pipeline_root_from_stdout(completed.stdout)
            self.assertEqual(pipeline_root.parent, output_parent)
            layout_root = pipeline_root / "step2_window_layout"
            python_root = pipeline_root / "step3_python_visualizations"
            manifest = json.loads((layout_root / "window-manifest.json").read_text(encoding="utf-8"))

            self.assertEqual(manifest["boneModes"], ["overview", "long-lived"])
            self.assertEqual(len(manifest["windows"]), 2)
            for window in manifest["windows"]:
                self.assertEqual(list(window["layoutPaths"]), manifest["boneModes"])
                for mode in manifest["boneModes"]:
                    relative_layout_path = Path(window["layoutPaths"][mode])
                    for timestamp in window["timestamps"]:
                        self.assertTrue((layout_root / relative_layout_path / f"graph-{timestamp}.json").is_file())
                        self.assertTrue(
                            (python_root / "graph-view" / relative_layout_path / f"graph-{timestamp}.html").is_file()
                        )
                    self.assertTrue(
                        (python_root / "conductance" / relative_layout_path / "conductance_by_timestamp.csv").is_file()
                    )
                    self.assertTrue(
                        (
                            python_root
                            / "conductance"
                            / relative_layout_path
                            / "conductance_by_timestamp_detailed.json"
                        ).is_file()
                    )
                    for stage in ("before", "after"):
                        self.assertTrue(
                            (
                                python_root
                                / "global-debug"
                                / relative_layout_path
                                / f"graph-global-{stage}.html"
                            ).is_file()
                        )
                self.assertTrue(
                    (
                        python_root
                        / "bone-mode-comparison"
                        / "windows"
                        / window["windowId"]
                        / "bone-mode-layout-comparison.html"
                    ).is_file()
                )

            self.assertTrue((python_root / "alluvial/alluvial_view.html").is_file())
            self.assertTrue((python_root / "alluvial/alluvial_view_bezier.html").is_file())
            dashboard_output_directory = python_root / "dashboard"
            dashboard_html = dashboard_output_directory / "dashboard-overview.html"
            long_lived_dashboard_html = dashboard_output_directory / "dashboard-long-lived.html"
            self.assertTrue(dashboard_html.is_file())
            self.assertTrue(long_lived_dashboard_html.is_file())
            self.assertEqual(completed.stdout.count("[ok] dashboard ->"), 2)
            self.assertEqual(completed.stdout.count("dashboard-overview.html"), 1)
            self.assertEqual(completed.stdout.count("dashboard-long-lived.html"), 1)
            self.assertIn(
                f"[dashboard] output_dir: {dashboard_output_directory}",
                completed.stdout,
            )
            dashboard_document = dashboard_html.read_text(encoding="utf-8")
            self.assertIn('id="alluvial-view"', dashboard_document)
            event_payload = self._dashboard_event_payload(dashboard_document)
            split_event = next(
                event for event in event_payload["events"]
                if event["eventType"] == "split"
            )
            catalog = load_window_manifest(layout_root)
            expected_window = select_window_for_timestamp(
                tuple(event_payload["canonicalTimestamps"]),
                catalog.windows,
                split_event["sourceTimestamp"],
            )
            self.assertEqual(expected_window.window_id, "window-index-0__range-0-4")
            self.assertIn(
                f'data-window-id="{expected_window.window_id}"',
                dashboard_document,
            )
            self.assertIn(split_event["eventGroupId"], dashboard_document)
            for community_id in (
                split_event["sourceCommunityIds"]
                + split_event["targetCommunityIds"]
            ):
                self.assertIn(community_id, dashboard_document)
            self._assert_dashboard_event_interaction(
                split_event,
                event_payload,
                expected_window.window_id,
                json.loads(
                    (layout_root / "community-transition-graph.json").read_text(
                        encoding="utf-8"
                    )
                ),
            )
            self.assertFalse((layout_root / "graph-0.json").exists())
            self.assertFalse((python_root / "graph-0.html").exists())

    @staticmethod
    def _pipeline_root_from_stdout(stdout: str) -> Path:
        prefix = "[pipeline] output_root: "
        matching_lines = [line for line in stdout.splitlines() if line.startswith(prefix)]
        if len(matching_lines) != 1:
            raise AssertionError(f"pipeline output root was not reported once:\n{stdout}")
        return Path(matching_lines[0][len(prefix):])

    @staticmethod
    def _write_six_snapshot_fixture(input_directory: Path) -> None:
        for timestamp in range(6):
            community_rows = (
                'source\t["a", "b", "c", "d"]\n'
                if timestamp <= 2
                else (
                    'target-left\t["a", "b"]\n'
                    'target-right\t["c", "d"]\n'
                )
            )
            (input_directory / f"communities-{timestamp}.txt").write_text(
                community_rows, encoding="utf-8"
            )
            (input_directory / f"graph-{timestamp}.txt").write_text(
                "a\tb\nc\td\n",
                encoding="utf-8",
            )

    @staticmethod
    def _dashboard_event_payload(dashboard_document: str) -> dict:
        """Read the event payload provided to the browser from the generated HTML."""

        prefix = '<script id="dashboard-event-window-payload" type="application/json">'
        start = dashboard_document.index(prefix) + len(prefix)
        end = dashboard_document.index("</script>", start)
        return json.loads(dashboard_document[start:end])

    def _assert_dashboard_event_interaction(
        self,
        event: dict,
        event_payload: dict,
        expected_window_id: str,
        canonical_graph: dict,
    ) -> None:
        """Use events from pipeline artifacts to exercise window switching and participant highlighting."""

        dynamic_community_ids = [
            community["dynamicCommunityId"]
            for community in canonical_graph["communities"]
            if (
                community["timestamp"] == event["sourceTimestamp"]
                and community["communityId"] in event["sourceCommunityIds"]
            )
            or (
                community["timestamp"] == event["targetTimestamp"]
                and community["communityId"] in event["targetCommunityIds"]
            )
        ]
        selection = {
            **event,
            "kind": "alluvial-event",
            "dynamicCommunityIds": dynamic_community_ids,
        }
        interaction_script = build_dashboard_interaction_script()
        harness = f'''
const assert = require("assert");
global.document = {{getElementById: () => null, querySelectorAll: () => [], readyState: "complete"}};
global.Plotly = {{restyle() {{ throw new Error("automatic initialization must not run"); }}}};
eval({json.dumps(interaction_script)});
const makeView = (communityId, eventGroupId) => ({{data: [{{meta: {{kind: "graph-nodes"}}, customdata: [
  {{kind: "graph-nodes", nodeId: "participant", communityId, dynamicCommunityId: "dynamic", eventGroupIds: [eventGroupId]}},
  {{kind: "graph-nodes", nodeId: "unrelated", communityId: "unrelated", dynamicCommunityId: "other", eventGroupIds: []}},
]}}]}});
const makeCard = (timestamp, windowId, view) => ({{dataset: {{timestamp: String(timestamp), windowId}}, hidden: true,
  classList: {{add() {{}}, remove() {{}}}}, setAttribute() {{}}, removeAttribute() {{}}, contains: (candidate) => candidate === view}});
const makeSection = (windowId) => ({{dataset: {{windowId}}, hidden: true}});
const event = {json.dumps(selection)};
const catalog = {json.dumps(event_payload)};
const sourceView = makeView(event.sourceCommunityIds[0], event.eventGroupId);
const targetView = makeView(event.targetCommunityIds[0], event.eventGroupId);
const otherView = makeView("unrelated", event.eventGroupId);
const graphViews = [sourceView, targetView, otherView];
const graphCards = [
  makeCard(event.sourceTimestamp, {json.dumps(expected_window_id)}, sourceView),
  makeCard(event.targetTimestamp, {json.dumps(expected_window_id)}, targetView),
  makeCard(event.targetTimestamp, catalog.windows.find((window) => window.windowId !== {json.dumps(expected_window_id)}).windowId, otherView),
];
const sections = catalog.windows.map((window) => makeSection(window.windowId));
const updates = new Map();
const interactions = createDashboardInteractions({{
  plotly: {{Plots: {{resize() {{}}}}, restyle(view, update) {{ updates.set(view, update["marker.opacity"][0]); }}}},
  alluvialView: {{on() {{}}, removeListener() {{}}}}, graphViews, graphCards,
  windowSections: sections, windowCatalog: catalog,
}});
assert.strictEqual(interactions.select(event), true);
assert.deepStrictEqual(sections.map((section) => section.hidden), catalog.windows.map(
  (window) => window.windowId !== {json.dumps(expected_window_id)},
));
assert.deepStrictEqual(updates.get(sourceView), [1, 0.8]);
assert.deepStrictEqual(updates.get(targetView), [1, 0.8]);
assert.strictEqual(updates.has(otherView), false);
'''
        completed = subprocess.run(
            [shutil.which("node") or "node", "-e", harness],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
