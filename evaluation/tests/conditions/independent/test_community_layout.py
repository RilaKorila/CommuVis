import math
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.conditions.independent.community_graph import build_independent_community_graph
from evaluation.conditions.independent.community_layout import IndependentLayoutSettings, generate_community_coordinates
from evaluation.datasets.window_inputs import Snapshot


class CommunityLayoutTest(unittest.TestCase):
    def test_normal_path_receives_all_communities_and_structural_weights(self) -> None:
        graph = build_independent_community_graph(Snapshot(
            1, {"left": ("a", "b"), "right": ("c",), "alone": ("d",)},
            (("a", "c"), ("b", "c")), ("a", "b", "c", "d"),
        ))

        def emit_fixture_output(command, **_kwargs):
            input_path = Path(next(part.split("=", 1)[1] for part in command if part.startswith("-PindependentGephiInput=")))
            output_path = Path(next(part.split("=", 1)[1] for part in command if part.startswith("-PindependentGephiOutput=")))
            rows = input_path.read_text(encoding="utf-8").splitlines()
            self.assertIn(f"node\tleft\t{math.log1p(2)!r}", rows)
            self.assertIn(f"node\tright\t{math.log1p(1)!r}", rows)
            self.assertIn("edge\tleft\tright\t2", rows)
            self.assertIn(f"node\talone\t{math.log1p(1)!r}", rows)
            output_path.write_text("alone\t0\t0\nleft\t1\t0\nright\t2\t0\n", encoding="utf-8")
            return type("Completed", (), {"returncode": 0})()

        with patch("evaluation.conditions.independent.community_layout.subprocess.run", side_effect=emit_fixture_output) as process:
            self.assertEqual(set(generate_community_coordinates(graph, seed=23)), {"left", "right", "alone"})
        self.assertIn("runIndependentGephiRunner", process.call_args.args[0])
        self.assertEqual(IndependentLayoutSettings().initial_iterations, 300)

    def test_rejects_nonstandard_settings_and_incomplete_runner_output(self) -> None:
        with self.assertRaisesRegex(ValueError, "normal LayoutService"):
            IndependentLayoutSettings(initial_iterations=4)
        graph = build_independent_community_graph(Snapshot(1, {"only": ("n",)}, (), ("n",)))

        def emit_incomplete_output(command, **_kwargs):
            output_path = Path(next(part.split("=", 1)[1] for part in command if part.startswith("-PindependentGephiOutput=")))
            output_path.write_text("", encoding="utf-8")
            return type("Completed", (), {"returncode": 0})()

        with patch("evaluation.conditions.independent.community_layout.subprocess.run", side_effect=emit_incomplete_output):
            with self.assertRaisesRegex(ArithmeticError, "incomplete"):
                generate_community_coordinates(graph, seed=1)

    def test_reports_gephi_process_failure(self) -> None:
        graph = build_independent_community_graph(Snapshot(1, {"only": ("n",)}, (), ("n",)))
        failed = type("Completed", (), {"returncode": 1, "stderr": "layout unavailable"})()
        with patch("evaluation.conditions.independent.community_layout.subprocess.run", return_value=failed):
            with self.assertRaisesRegex(RuntimeError, "layout unavailable"):
                generate_community_coordinates(graph, seed=1)


if __name__ == "__main__":
    unittest.main()
