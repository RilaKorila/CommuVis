"""Verify condition B generation records and output destinations."""

import json
from math import log1p
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.conditions.shared_window.run import create_shared_window_run_record, write_shared_window_run_record
from evaluation.datasets.window_inputs import Snapshot, WeightedCommunityEdge, WindowInputs


class SharedWindowRunTest(unittest.TestCase):
    def test_success_records_window_graph_without_comparison_coordinates(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = root / "inputs"
            source = root / "normal-artifact"
            inputs.mkdir()
            source.mkdir()
            (source / "window-manifest.json").write_text(json.dumps({"windows": [
                {"windowId": "window-0", "layoutPaths": {"overview": "windows/window-0/overview"}}
            ]}), encoding="utf-8")
            initial_directory = source / "windows" / "window-0" / "overview"
            initial_directory.mkdir(parents=True)
            (initial_directory / "graph-global-before.json").write_text("{}", encoding="utf-8")
            for timestamp, community_id, node_id in ((0, "a", "n0"), (1, "b", "n1")):
                (inputs / f"communities-{timestamp}.txt").write_text(f'{community_id}\t["{node_id}"]\n', encoding="utf-8")
                (inputs / f"graph-{timestamp}.txt").write_text("", encoding="utf-8")
            bundle = WindowInputs(
                "window-0", "overview", (0, 1), (),
                {0: Snapshot(0, {"a": ("n0",)}, (), ("n0",)),
                 1: Snapshot(1, {"b": ("n1",)}, (), ("n1",))},
                {"communities": [
                    {"timestamp": 0, "communityId": "a", "dynamicCommunityId": "d0", "nodeIds": ["n0"]},
                    {"timestamp": 1, "communityId": "b", "dynamicCommunityId": "d1", "nodeIds": ["n1"]},
                ]}, {}, {"d0": (0.0, 0.0), "d1": (4.0, 0.0)},
                {"d0": log1p(1), "d1": log1p(1)},
                (WeightedCommunityEdge("d0", "d1", 1),),
                (WeightedCommunityEdge("d0", "d1", 1),),
            )
            with patch("evaluation.conditions.shared_window.run.load_window_inputs", return_value=bundle):
                record = create_shared_window_run_record(
                    inputs, source, "window-0", "overview", dataset="fixture",
                    fallback_seed=7, commit="abc",
                )
            self.assertEqual(record["status"], "success")
            self.assertEqual(record["condition"], "B")
            self.assertEqual(record["adopted_iteration"], 200)
            self.assertEqual(record["layout"]["transition_weight"], 0.0)
            self.assertNotIn("display", record["layout"])
            self.assertEqual(len(record["input_hashes"]["graph-global-before"]), 64)
            self.assertEqual(len(record["layout"]["snapshots"]), 2)
            self.assertEqual(record["layout"]["snapshots"][0]["nodes"][0]["id"], "n0")
            self.assertNotIn("pixel_x", record["layout"]["snapshots"][0]["nodes"][0])
            self.assertEqual(record["layout"]["fallback"]["rule"], "bone -> previous timestamp dynamic ID -> centroid jitter")
            self.assertIn("Bone-to-Bone", record["layout"]["fallback"]["anchor_unavailable_reason"])
            output_path = root / "results" / "b.json"
            write_shared_window_run_record(record, output_path)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), record)
            with self.assertRaises(FileExistsError):
                write_shared_window_run_record(record, output_path)

    def test_input_failure_is_recorded_without_partial_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch("evaluation.conditions.shared_window.run.load_window_inputs", side_effect=ValueError("bad projection")):
                record = create_shared_window_run_record(
                    root, root, "window-0", "overview", dataset="fixture",
                    fallback_seed=7, commit="abc",
                )
            self.assertEqual(record["status"], "failed")
            self.assertEqual(record["failure_stage"], "input")
            self.assertIsNone(record["layout"])


if __name__ == "__main__":
    unittest.main()
