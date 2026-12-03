import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.conditions.independent.community_layout import IndependentLayoutSettings
from evaluation.conditions.independent.run import create_independent_run_record, write_independent_run_record
from evaluation.layout.optimizer import LayoutOptimizationSettings


class IndependentRunTest(unittest.TestCase):
    def test_success_record_is_timestamp_scoped_and_reports_unseeded_gephi(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            input_directory = Path(temporary) / "input"
            input_directory.mkdir()
            (input_directory / "communities-2.txt").write_text('left\t["a"]\nright\t["b"]\n', encoding="utf-8")
            (input_directory / "graph-2.txt").write_text("a b\n", encoding="utf-8")
            settings = IndependentLayoutSettings()
            optimization_settings = LayoutOptimizationSettings()
            arguments = dict(dataset="sample", seed=11, commit="abc123", settings=settings, optimization_settings=optimization_settings)
            with patch("evaluation.conditions.independent.snapshot_layout.generate_community_coordinates", return_value={"left": (0.0, 0.0), "right": (2.0, 0.0)}):
                record = create_independent_run_record(input_directory, 2, **arguments)
            self.assertEqual(record["status"], "success")
            self.assertEqual(record["schema_version"], "independent-layout/v2")
            self.assertEqual(record["adopted_iteration"], 200)
            self.assertEqual(record["optimizer"]["initial_layout"]["iterations"], 300)
            self.assertFalse(record["optimizer"]["initial_layout"]["seed_effective"])
            self.assertEqual(record["optimizer"]["structural_optimization"]["weights"]["transition"], 0.0)
            self.assertEqual(record["optimizer"]["structural_optimization"]["adoption_rule"], "final_iteration")
            self.assertIsNone(record["failure_stage"])
            self.assertEqual(record["window"], None)
            self.assertEqual(record["mode"], None)
            self.assertEqual(len(record["input_hashes"]["graph"]), 64)
            self.assertEqual({node["id"] for node in record["layout"]["nodes"]}, {"a", "b"})
            self.assertTrue(all("initial_x" in community and "initial_y" in community for community in record["layout"]["communities"]))
            output_path = Path(temporary) / "results" / "a.json"
            write_independent_run_record(record, output_path)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), record)
            with self.assertRaises(FileExistsError):
                write_independent_run_record(record, output_path)

            with self.assertRaisesRegex(ValueError, "fixed 200-iteration"):
                create_independent_run_record(
                    input_directory, 2, dataset="sample", seed=11, commit="abc123",
                    optimization_settings=LayoutOptimizationSettings(iterations=0),
                )

    def test_failure_run_records_reason_instead_of_partial_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            record = create_independent_run_record(Path(temporary), 8, dataset="sample", seed=1, commit="abc123")
            self.assertEqual(record["status"], "failed")
            self.assertIsNone(record["adopted_iteration"])
            self.assertIsNone(record["layout"])
            self.assertEqual(record["failure_stage"], "input")
            self.assertIn("FileNotFoundError", record["missing_reason"])

    def test_layout_failure_is_recorded_without_partial_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            input_directory = Path(temporary)
            (input_directory / "communities-2.txt").write_text('left\t["a"]\n', encoding="utf-8")
            (input_directory / "graph-2.txt").write_text("", encoding="utf-8")
            with patch("evaluation.conditions.independent.run.layout_snapshot", side_effect=RuntimeError("Gephi failed")):
                record = create_independent_run_record(input_directory, 2, dataset="sample", seed=1, commit="abc123")
            self.assertEqual(record["status"], "failed")
            self.assertEqual(record["failure_stage"], "layout")
            self.assertIsNone(record["adopted_iteration"])
            self.assertIsNone(record["layout"])
            self.assertIn("Gephi failed", record["missing_reason"])

if __name__ == "__main__":
    unittest.main()
