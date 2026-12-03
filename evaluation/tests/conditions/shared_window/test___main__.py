"""Verify the condition B CLI entry point."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.conditions.shared_window.__main__ import main


class SharedWindowMainTest(unittest.TestCase):
    def test_cli_passes_window_and_writes_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output_path = Path(temporary) / "b.json"
            argv = [
                "shared_window", "--input-dir", temporary, "--layout-root", temporary,
                "--window", "w0", "--mode", "overview", "--dataset", "fixture",
                "--fallback-seed", "3", "--commit", "abc", "--output", str(output_path),
            ]
            with patch.object(sys, "argv", argv), \
                 patch("evaluation.conditions.shared_window.__main__.create_shared_window_run_record", return_value={"status": "success"}) as create, \
                 patch("evaluation.conditions.shared_window.__main__.write_shared_window_run_record") as write:
                main()
            self.assertEqual(create.call_args.args[2:4], ("w0", "overview"))
            self.assertEqual(create.call_args.kwargs["fallback_seed"], 3)
            write.assert_called_once_with({"status": "success"}, output_path)


if __name__ == "__main__":
    unittest.main()
