"""Verify correspondence between original snapshots and window inputs."""

import json
from pathlib import Path
import tempfile
import unittest

from dashboard_pipeline.tests.helpers.graph_fixtures import split_graph
from evaluation.datasets.window_inputs import load_snapshot, load_window_inputs


class WindowInputsTest(unittest.TestCase):
    def test_snapshot_loader_uses_only_one_timestamp_raw_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            input_directory = Path(temporary)
            (input_directory / "communities-4.txt").write_text(
                'left\t["a", "b"]\nright\t["c"]\n', encoding="utf-8"
            )
            (input_directory / "graph-4.txt").write_text("a\tb\na\tc\n", encoding="utf-8")
            snapshot = load_snapshot(input_directory, 4)
            self.assertEqual(snapshot.communities, {"left": ("a", "b"), "right": ("c",)})
            self.assertEqual(snapshot.edges, (("a", "b"), ("a", "c")))
            self.assertEqual(snapshot.node_ids, ("a", "b", "c"))

    def test_window_inputs_align_raw_snapshot_canonical_projection_and_bone_edges(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = root / "inputs"
            layouts = root / "layouts"
            inputs.mkdir()
            layouts.mkdir()
            self._write_split_bundle(inputs, layouts)

            bundle = load_window_inputs(inputs, layouts, "window-index-0__range-0-1", "overview")

            self.assertEqual(bundle.timestamps, (0, 1))
            self.assertEqual(bundle.event_group_ids, ("event:0:c0:split",))
            self.assertEqual(tuple(bundle.bone_coordinates), ("dyn-0", "dyn-1"))
            self.assertEqual(
                [(edge.source, edge.target, edge.weight) for edge in bundle.structural_edges],
                [("dyn-0", "dyn-1", 1)],
            )
            self.assertEqual(
                [(edge.source, edge.target, edge.weight) for edge in bundle.transition_edges],
                [("dyn-0", "dyn-1", 1)],
            )

            (inputs / "graph-1.txt").write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "edge集合が一致"):
                load_window_inputs(inputs, layouts, "window-index-0__range-0-1", "overview")

    @staticmethod
    def _write_split_bundle(inputs: Path, layouts: Path) -> None:
        graph = split_graph()
        (layouts / "community-transition-graph.json").write_text(json.dumps(graph), encoding="utf-8")
        (inputs / "communities-0.txt").write_text('c0\t["n1", "n2"]\n', encoding="utf-8")
        (inputs / "graph-0.txt").write_text("n1\tn2\n", encoding="utf-8")
        (inputs / "communities-1.txt").write_text('c1\t["n1"]\nc2\t["n2"]\n', encoding="utf-8")
        (inputs / "graph-1.txt").write_text("n1\tn2\n", encoding="utf-8")
        window_id = "window-index-0__range-0-1"
        relative_path = f"windows/{window_id}/overview"
        (layouts / "window-manifest.json").write_text(json.dumps({
            "boneModes": ["overview"],
            "windows": [{
                "windowId": window_id,
                "startIndex": 0,
                "timestamps": [0, 1],
                "containedEventGroupIds": ["event:0:c0:split"],
                "layoutPaths": {"overview": relative_path},
            }],
        }), encoding="utf-8")
        projection_directory = layouts / relative_path
        projection_directory.mkdir(parents=True)
        for timestamp, memberships in ((0, (("n1", "c0", "dyn-0"), ("n2", "c0", "dyn-0"))),
                                       (1, (("n1", "c1", "dyn-0"), ("n2", "c2", "dyn-1")))):
            nodes = [{
                "id": node_id, "x": float(index), "y": float(timestamp),
                "metanodeId": community_id, "communityId": community_id,
                "dynamicCommunityId": dynamic_id, "eventGroupIds": ["event:0:c0:split"],
            } for index, (node_id, community_id, dynamic_id) in enumerate(memberships)]
            (projection_directory / f"graph-{timestamp}.json").write_text(json.dumps({
                "nodes": nodes,
                "links": [{"id": "edge-n1-n2", "source": "n1", "target": "n2"}],
            }), encoding="utf-8")
        (projection_directory / "graph-global-before.json").write_text(json.dumps({
            "nodes": [
                {"id": "dyn-0", "metanodeId": "dyn-0", "x": 0.0, "y": 0.0, "layoutWeight": 2.0},
                {"id": "dyn-1", "metanodeId": "dyn-1", "x": 1.0, "y": 0.0, "layoutWeight": 1.0},
            ],
            "structural_links": [{"source": "dyn-0", "target": "dyn-1"}],
            "transition_links": [{"source": "dyn-0", "target": "dyn-1"}],
        }), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
