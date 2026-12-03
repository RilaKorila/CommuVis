import unittest
from pathlib import Path

from dashboard_pipeline.dashboard.dashboard_window_artifact_adapter import GraphViewWindowArtifactSourceAdapter
from dashboard_pipeline.dashboard.dashboard_window_manifest import load_window_manifest


CONTRACT_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[3]
    / "visualizeDynamicGraph"
    / "src"
    / "test"
    / "resources"
    / "contracts"
    / "window-layout-bundle"
)


class DashboardWindowArtifactContractTest(unittest.TestCase):
    def test_reads_exact_kotlin_manifest_and_graph_layout_contract(self) -> None:
        catalog = load_window_manifest(CONTRACT_FIXTURE_ROOT)
        source = GraphViewWindowArtifactSourceAdapter(
            CONTRACT_FIXTURE_ROOT,
            catalog,
        )

        canonical_graph = source.load_canonical_graph()

        self.assertEqual(canonical_graph["timestamps"], [0])
        self.assertEqual(
            tuple(catalog.bone_mode_serialized_names),
            ("overview",),
        )
        self.assertEqual(len(catalog.windows), 1)
        window = catalog.windows[0]
        self.assertEqual(window.window_id, "window-index-0__range-0-0")
        self.assertEqual(window.timestamps, (0,))
        self.assertEqual(
            window.layout_paths[catalog.bone_mode_serialized_names[0]],
            "windows/window-index-0__range-0-0/overview",
        )

        bundle = source.load_window_bundle(
            window.window_id,
            catalog.bone_mode_serialized_names[0],
        )

        self.assertEqual(bundle.window_id, window.window_id)
        self.assertEqual(bundle.timestamps, window.timestamps)
        self.assertEqual(tuple(bundle.graph_layouts_by_timestamp), window.timestamps)
        self.assertEqual(
            set(bundle.graph_layouts_by_timestamp[0]),
            {"nodes", "links"},
        )

        layout_directory = CONTRACT_FIXTURE_ROOT / window.layout_paths[
            catalog.bone_mode_serialized_names[0]
        ]
        self.assertEqual(
            {path.name for path in layout_directory.iterdir()},
            {
                "graph-0.json",
                "graph-global-before.json",
                "graph-global-after.json",
            },
        )


if __name__ == "__main__":
    unittest.main()
