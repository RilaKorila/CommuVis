import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.conditions.independent.__main__ import main


class MainTest(unittest.TestCase):
    def test_success_run_is_saved(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_path = Path(temporary) / "success.json"
            arguments = [
                "independent", "--input-dir", temporary, "--timestamp", "8",
                "--dataset", "sample", "--seed", "1", "--commit", "abc123",
                "--output", str(output_path),
            ]
            with patch.object(sys, "argv", arguments):
                with patch("evaluation.conditions.independent.__main__.create_independent_run_record", return_value={"status": "success"}):
                    main()
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), {"status": "success"})

    def test_full_success_path_runs_gephi_optimizer_and_saves_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            input_directory = Path(temporary) / "input"
            input_directory.mkdir()
            (input_directory / "communities-8.txt").write_text('left\t["a"]\nright\t["b"]\n', encoding="utf-8")
            (input_directory / "graph-8.txt").write_text("a b\n", encoding="utf-8")
            output_path = Path(temporary) / "success.json"
            arguments = [
                "independent", "--input-dir", str(input_directory), "--timestamp", "8",
                "--dataset", "sample", "--seed", "1", "--commit", "abc123",
                "--output", str(output_path),
            ]
            with patch.object(sys, "argv", arguments):
                main()
            record = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "success")
            self.assertEqual(record["adopted_iteration"], 200)
            self.assertEqual({node["id"] for node in record["layout"]["nodes"]}, {"a", "b"})
            self.assertEqual(len(record["layout"]["communities"]), 2)

    def test_failure_run_is_saved_and_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_path = Path(temporary) / "failed.json"
            arguments = [
                "independent", "--input-dir", temporary, "--timestamp", "8",
                "--dataset", "sample", "--seed", "1", "--commit", "abc123",
                "--output", str(output_path),
            ]
            with patch.object(sys, "argv", arguments):
                with self.assertRaises(SystemExit) as exit_result:
                    main()
            self.assertEqual(exit_result.exception.code, 1)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["status"], "failed")


if __name__ == "__main__":
    unittest.main()
