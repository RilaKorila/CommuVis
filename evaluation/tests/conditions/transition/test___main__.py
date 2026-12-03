"""Verify the B/C comparison CLI entry point."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from evaluation.conditions.transition.__main__ import main


class TransitionMainTest(unittest.TestCase):
    def test_cli_reads_existing_records_and_writes_only_new_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "verification.json"
            argv = ["transition", "--input-dir", temporary, "--layout-root", temporary,
                    "--b-record", str(Path(temporary) / "b.json"), "--output", str(output)]
            with patch.object(sys, "argv", argv), \
                 patch("evaluation.conditions.transition.__main__.create_transition_verification_record", return_value={"status": "verified"}) as create, \
                 patch("evaluation.conditions.transition.__main__.write_transition_verification_record") as write:
                main()
            self.assertEqual(create.call_args.args[2], Path(temporary) / "b.json")
            write.assert_called_once_with({"status": "verified"}, output)


if __name__ == "__main__":
    unittest.main()
