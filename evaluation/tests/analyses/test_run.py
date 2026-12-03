from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.analyses.run import run_ab_stability, run_bc_transition
from evaluation.analyses.bc_transition import create_bc_pair_records
from evaluation.common.display_coordinates import PixelViewport
from evaluation.tests.analyses.test_bc_transition import BCTransitionTest
from evaluation.tests.analyses.test_result_jsonl import valid_row


class ABRunTest(unittest.TestCase):
    def test_output_is_validated_before_summary_and_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (patch("evaluation.analyses.run.CanonicalTransitionValidationContext.load") as canonical,
                  patch("evaluation.analyses.run.load_window_manifest") as manifest,
                  patch("evaluation.analyses.run.create_ab_pair_records") as create,
                  patch("evaluation.analyses.run.create_non_event_adjacent_records") as create_auxiliary):
                canonical.return_value.canonical_graph = {"timestamps": [0, 1]}
                manifest.return_value = {"windows": []}
                create.return_value = ([valid_row()], {"analyzed_event_mode_pairs": 1})
                create_auxiliary.return_value = ([], {"analyzed_event_mode_pairs": 0})
                pair_path, auxiliary_path, summary_path = run_ab_stability(
                    root, dataset="demo", a_paths={}, b_paths={},
                    viewport=PixelViewport(0, 0, 100, 100), output_directory=root / "results")
                self.assertEqual(len(pair_path.read_text(encoding="utf-8").splitlines()), 1)
                self.assertEqual(auxiliary_path.read_text(encoding="utf-8"), "")
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
                self.assertEqual(summary["coverage"]["analyzed_event_mode_pairs"], 1)
                self.assertEqual(summary["by_dataset_mode"][0]["event_count"], 1)
                self.assertEqual(summary["non_event_adjacent_auxiliary"]["by_dataset_mode"], [])
                with self.assertRaises(FileExistsError):
                    run_ab_stability(root, dataset="demo", a_paths={}, b_paths={},
                                     viewport=PixelViewport(0, 0, 100, 100), output_directory=root / "results")
                self.assertEqual(create.call_count, 1)

    def test_bc_output_is_validated_and_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            graph, windows, b_paths, c_paths = BCTransitionTest()._fixture(root)
            bc_rows, bc_coverage = BCTransitionTest()._compare(graph, windows, b_paths, c_paths)
            with (patch("evaluation.analyses.run.CanonicalTransitionValidationContext.load") as canonical,
                  patch("evaluation.analyses.run.load_window_manifest") as manifest,
                  patch("evaluation.analyses.run.create_bc_pair_records") as create):
                canonical.return_value.canonical_graph = graph
                manifest.return_value = windows
                create.return_value = (bc_rows, bc_coverage)
                pair_path, summary_path = run_bc_transition(
                    root, dataset="demo", b_paths={}, c_paths={},
                    display_settings_path=root / "display.json", output_directory=root / "results")
                self.assertEqual(len(pair_path.read_text(encoding="utf-8").splitlines()), 1)
                self.assertEqual(json.loads(summary_path.read_text(encoding="utf-8"))["coverage"]
                                 ["analyzed_event_mode_pairs"], 1)
                with self.assertRaises(FileExistsError):
                    run_bc_transition(root, dataset="demo", b_paths={}, c_paths={},
                                      display_settings_path=root / "display.json", output_directory=root / "results")


if __name__ == "__main__":
    unittest.main()
