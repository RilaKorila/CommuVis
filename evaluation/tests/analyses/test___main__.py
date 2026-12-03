from __future__ import annotations

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from evaluation.analyses.__main__ import _source_paths, main


class ABMainTest(unittest.TestCase):
    def test_source_key_validation(self) -> None:
        self.assertEqual(_source_paths(["0=a.json"], kind="a"), {0: Path("a.json")})
        self.assertEqual(_source_paths(["w0:overview=b.json"], kind="b"),
                         {("w0", "overview"): Path("b.json")})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            _source_paths(["0=a.json", "0=b.json"], kind="a")
        with self.assertRaisesRegex(ValueError, "WINDOW:MODE"):
            _source_paths(["w0=b.json"], kind="b")

    def test_cli_passes_independent_a_and_window_b_sources(self) -> None:
        arguments = ["evaluation.analyses", "--layout-root", "root", "--dataset", "demo",
                     "--a-record", "0=a.json", "--b-record", "w0:overview=b.json",
                     "--viewport-width", "100", "--viewport-height", "80", "--output-directory", "results"]
        with (patch.object(sys, "argv", arguments),
              patch("evaluation.analyses.__main__.run_ab_stability") as run):
            run.return_value = (Path("results/pairs.jsonl"), Path("results/auxiliary.jsonl"),
                                Path("results/summary.json"))
            main()
            self.assertEqual(run.call_args.kwargs["a_paths"], {0: Path("a.json")})
            self.assertEqual(run.call_args.kwargs["b_paths"], {("w0", "overview"): Path("b.json")})
            self.assertEqual(run.call_args.kwargs["viewport"].height, 80)

    def test_cli_passes_b_and_c_sources_without_graph_viewport(self) -> None:
        arguments = ["evaluation.analyses", "--layout-root", "root", "--dataset", "demo",
                     "--b-record", "w0:overview=b.json",
                     "--c-verification-record", "w0:overview=c.json",
                     "--display-settings", "display.json", "--output-directory", "results"]
        with (patch.object(sys, "argv", arguments),
              patch("evaluation.analyses.__main__.run_bc_transition") as run):
            run.return_value = (Path("results/bc-transition-pairs.jsonl"),
                                Path("results/bc-transition-summary.json"))
            main()
            self.assertEqual(run.call_args.kwargs["b_paths"], {("w0", "overview"): Path("b.json")})
            self.assertEqual(run.call_args.kwargs["c_paths"], {("w0", "overview"): Path("c.json")})
            self.assertEqual(run.call_args.kwargs["display_settings_path"], Path("display.json"))


if __name__ == "__main__":
    unittest.main()
