"""Verify storage of C verification results and selection of the comparison scope."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.common.run_metadata import sha256_file
from evaluation.conditions.transition.artifacts import NormalConditionArtifacts, NormalMetricsDivergenceError
from evaluation.conditions.transition.run import create_transition_verification_record, write_transition_verification_record
from evaluation.conditions.transition.replay import ReplayDivergenceError
from evaluation.conditions.transition.verification import TransitionVerification
from evaluation.datasets.window_inputs import Snapshot, WindowInputs


class TransitionRunTest(unittest.TestCase):
    def test_graph_mismatch_limits_analysis_to_global_and_does_not_replace_c(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            b_path = root / "b.json"
            b_path.write_text(json.dumps({"dataset": "fixture", "window": "w0", "mode": "overview"}), encoding="utf-8")
            layout_dir = root / "windows" / "w0" / "overview"
            layout_dir.mkdir(parents=True)
            before = layout_dir / "graph-global-before.json"
            after = layout_dir / "graph-global-after.json"
            graph_view = layout_dir / "graph-0.json"
            metrics = root / "optimization-metrics" / "overview" / "layout-optimization-metrics.csv"
            metrics.parent.mkdir(parents=True)
            before.write_text("before", encoding="utf-8")
            after.write_text("after", encoding="utf-8")
            graph_view.write_text("original Graph View", encoding="utf-8")
            metrics.write_text("metrics", encoding="utf-8")
            bundle = WindowInputs("w0", "overview", (0,), (),
                                  {0: Snapshot(0, {"a": ("n0",)}, (), ("n0",))},
                                  {}, {}, {"d0": (0.0, 0.0)}, {"d0": 1.0}, (), ())
            artifacts = NormalConditionArtifacts(bundle, before, after, metrics, {"d0": (0.0, 0.0)}, ())
            verification = TransitionVerification(True, True, False, 0.0, 0.0, 0.4,
                                                  ("timestamp 0: Graph View coordinates differ",), ())
            convergence = {"adoption_matches": True, "b_diagnostic_replay_matches_saved_final": True,
                           "b_missing_reason": None}
            with patch("evaluation.conditions.transition.run.load_normal_condition_artifacts", return_value=artifacts), \
                 patch("evaluation.conditions.transition.run.verify_transition_replay", return_value=verification), \
                 patch("evaluation.conditions.transition.run.diagnose_convergence", return_value=convergence):
                record = create_transition_verification_record(root, root, b_path)
            self.assertEqual(record["status"], "unverified")
            self.assertEqual(record["analysis_scope"], "global_only")
            self.assertEqual(record["normal_artifacts"]["graph_view_sha256"]["0"], sha256_file(graph_view))
            graph_view.write_text("changed Graph View", encoding="utf-8")
            self.assertNotEqual(record["normal_artifacts"]["graph_view_sha256"]["0"], sha256_file(graph_view))
            self.assertEqual(after.read_text(encoding="utf-8"), "after")
            output = root / "evaluation" / "verification.json"
            write_transition_verification_record(record, output)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), record)
            with self.assertRaises(FileExistsError):
                write_transition_verification_record(record, output)

            divergence = ReplayDivergenceError(22, {"iteration": 21, "total_loss": 5.0}, "nonfinite metrics")
            with patch("evaluation.conditions.transition.run.load_normal_condition_artifacts", return_value=artifacts), \
                 patch("evaluation.conditions.transition.run.verify_transition_replay", side_effect=divergence), \
                 patch("evaluation.conditions.transition.run.diagnose_convergence", return_value={
                     "C": {"diverged": False, "diagnostic_replay_diverged": True,
                           "diagnostic_replay_divergence_iteration": 22},
                     "B": {"diverged": False},
                 }):
                failed_replay = create_transition_verification_record(root, root, b_path)
            self.assertEqual(failed_replay["status"], "unverified")
            self.assertEqual(failed_replay["convergence"]["C"]["diagnostic_replay_divergence_iteration"], 22)
            self.assertIn("iteration 22", failed_replay["missing_reason"])

            with patch("evaluation.conditions.transition.run.load_normal_condition_artifacts",
                       side_effect=NormalMetricsDivergenceError(81, {"iteration": 80, "total_loss": 3.0})):
                normal_divergence = create_transition_verification_record(root, root, b_path)
            self.assertEqual(normal_divergence["status"], "unverified")
            self.assertTrue(normal_divergence["convergence"]["C"]["diverged"])
            self.assertEqual(normal_divergence["convergence"]["C"]["divergence_iteration"], 81)

            with patch("evaluation.conditions.transition.run.load_normal_condition_artifacts",
                       side_effect=ValueError("timestamp 0: condition B Graph View differs from its input and layout")):
                invalid_b = create_transition_verification_record(root, root, b_path)
            self.assertEqual(invalid_b["status"], "failed")
            self.assertEqual(invalid_b["failure_stage"], "input")
            self.assertIn("condition B Graph View", invalid_b["missing_reason"])


if __name__ == "__main__":
    unittest.main()
