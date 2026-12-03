from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analyses.bc_transition import (
    _measure, create_bc_pair_records, summarize_bc_transition_records, validate_bc_comparison_row,
)
from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport
from evaluation.analyses.result_jsonl import load_comparison_jsonl, write_comparison_jsonl
from evaluation.common.run_metadata import sha256_file


class BCTransitionTest(unittest.TestCase):
    def _fixture(self, root: Path) -> tuple[dict, dict, dict[tuple[str, str], Path], dict[tuple[str, str], Path]]:
        canonical = {
            "timestamps": [0, 1],
            "communities": [
                {"timestamp": 0, "communityId": "source", "dynamicCommunityId": "d-source", "nodeIds": ["s"]},
                {"timestamp": 0, "communityId": "other", "dynamicCommunityId": "d-other", "nodeIds": ["o"]},
                {"timestamp": 1, "communityId": "child", "dynamicCommunityId": "d-child", "nodeIds": ["c"]},
                {"timestamp": 1, "communityId": "child-inherited", "dynamicCommunityId": "d-source", "nodeIds": ["s"]},
                {"timestamp": 1, "communityId": "other-next", "dynamicCommunityId": "d-other", "nodeIds": ["o"]},
            ],
            "transitions": [
                {"transitionId": "t-event", "sourceTimestamp": 0, "targetTimestamp": 1,
                 "sourceCommunityId": "source", "targetCommunityId": "child", "overlapCount": 3},
                {"transitionId": "t-inherited", "sourceTimestamp": 0, "targetTimestamp": 1,
                 "sourceCommunityId": "source", "targetCommunityId": "child-inherited", "overlapCount": 1},
            ],
            "events": [{"eventGroupId": "split-1", "eventType": "split", "sourceTimestamp": 0,
                        "targetTimestamp": 1, "sourceCommunityIds": ["source"],
                        "targetCommunityIds": ["child", "child-inherited"],
                        "transitionIds": ["t-event", "t-inherited"]}],
        }
        manifest = {"boneModes": ["overview"], "windows": [{"windowId": "w0", "startIndex": 0,
                    "timestamps": [0, 1], "containedEventGroupIds": ["split-1"]}]}
        (root / "community-transition-graph.json").write_text(json.dumps(canonical), encoding="utf-8")
        (root / "window-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (root / "display.json").write_text(json.dumps({
            "x_axis": {"minimum": -2, "maximum": 10}, "y_axis": {"minimum": -6, "maximum": 6},
            "viewport": {"left": 0, "top": 0, "width": 520, "height": 460},
            "marker_diameter_px": 6,
        }), encoding="utf-8")
        b_record = {"schema_version": "shared-window-layout/v1", "condition": "B", "status": "success",
                    "dataset": "demo", "window": "w0", "mode": "overview", "fallback_seed": 7, "commit": "b",
                    "source_artifact": str(root.resolve()),
                    "input_hashes": {name: sha256_file(root / name) for name in (
                        "community-transition-graph.json", "window-manifest.json")},
                    "layout": {"transition_weight": 0.0, "communities": [
                        {"dynamic_community_id": "d-source", "x": 0, "y": 0},
                        {"dynamic_community_id": "d-child", "x": 8, "y": 0},
                        {"dynamic_community_id": "d-other", "x": 3, "y": 0},
                    ], "transition_edges": [
                        {"source": "d-source", "target": "d-child", "weight": 3},
                        {"source": "d-other", "target": "d-child", "weight": 2},
                    ]}}
        b_path = root / "b.json"
        b_path.write_text(json.dumps(b_record), encoding="utf-8")
        final_path = root / "graph-global-after.json"
        final_path.write_text(json.dumps({"nodes": [
            {"id": "d-source", "metanodeId": "d-source", "x": 0, "y": 0},
            {"id": "d-child", "metanodeId": "d-child", "x": 2, "y": 0},
            {"id": "d-other", "metanodeId": "d-other", "x": 8, "y": 0},
        ]}), encoding="utf-8")
        c_record = {"condition": "C", "status": "unverified", "analysis_scope": "global_only", "dataset": "demo",
                    "window": "w0", "mode": "overview", "b_record_sha256": sha256_file(b_path),
                    "normal_artifact_root": str(root.resolve()),
                    "verification": {"global_coordinates_match": True, "metrics_match": True},
                    "convergence": {"adoption_matches": True, "b_diagnostic_replay_matches_saved_final": True},
                    "normal_artifacts": {"final_global": str(final_path),
                                         "final_global_sha256": sha256_file(final_path)}}
        c_path = root / "c-verification.json"
        c_path.write_text(json.dumps(c_record), encoding="utf-8")
        return canonical, manifest, {("w0", "overview"): b_path}, {("w0", "overview"): c_path}

    def _compare(self, canonical: dict, manifest: dict, b_paths: dict, c_paths: dict):
        root = Path(json.loads(next(iter(b_paths.values())).read_text(encoding="utf-8"))["source_artifact"])
        return create_bc_pair_records(
            canonical, manifest, dataset="demo", b_paths=b_paths, c_paths=c_paths,
            display_settings_path=root / "display.json",
        )

    def test_records_canonical_to_bone_coverage_and_paired_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, b_paths, c_paths = self._fixture(Path(directory))
            records, coverage = self._compare(canonical, manifest, b_paths, c_paths)
            self.assertEqual(coverage["analyzed_event_mode_pairs"], 1)
            row = records[0]
            self.assertEqual(row["coverage"]["canonical_transition_count"], 2)
            self.assertEqual(row["coverage"]["same_dynamic_transition_count"], 1)
            self.assertEqual(row["coverage"]["covered_transition_count"], 1)
            self.assertEqual(row["coverage"]["coverage_fraction"], 1.0)
            self.assertEqual(row["coverage"]["unique_covered_pair_count"], 1)
            self.assertEqual(row["coverage"]["covered_overlap_count"], 3)
            self.assertEqual(row["coverage"]["all_bone_noninherited_pair_count"], 1)
            self.assertEqual(row["transition_mappings"][1]["status"], "same_dynamic_id")
            self.assertEqual(row["conditions"]["B"]["metrics"]["weighted_pair_distance"]["value"], 17.0)
            self.assertEqual(row["conditions"]["C"]["metrics"]["weighted_pair_distance"]["value"], 9.0)
            self.assertGreater(row["paired_differences"]["participant_distance_median"]["value"], 0)
            self.assertGreater(row["paired_differences"]["correspondence_rank"]["value"], 0)
            self.assertLess(row["paired_differences"]["nonparticipant_separation_margin"]["value"], 0)
            self.assertNotEqual(row["display"]["x_axis"], {"minimum": -1, "maximum": 1})
            self.assertIsNone(row["conditions"]["C"]["seed"])
            self.assertEqual(row["conditions"]["C"]["seed_missing_reason"], "normal_run_seed_not_recorded")
            summary = summarize_bc_transition_records(records)
            self.assertTrue(any(group["coverage_scope"] == "all_split_merge" and group["coverage_band"] == "all"
                                for group in summary["by_dataset_mode_event_type"]))
            self.assertEqual(summary["by_dataset_mode_event_type"][0]["event_type"], "split")
            self.assertTrue(any(group["metrics"]["participant_distance_median"]["improved_for_c_count"] == 1
                                for group in summary["by_dataset_mode_event_type"]))
            self.assertTrue(any(group["metrics"]["nonparticipant_separation_margin"]["improved_for_c_count"] == 1
                                for group in summary["by_dataset_mode_event_type"]))
            row["coverage"]["covered_transition_count"] = "1"
            with self.assertRaisesRegex(ValueError, "covered_transition_count"):
                validate_bc_comparison_row(row)

    def test_unverified_c_and_duplicate_event_summary_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, b_paths, c_paths = self._fixture(Path(directory))
            payload = json.loads(c_paths[("w0", "overview")].read_text(encoding="utf-8"))
            payload["verification"]["global_coordinates_match"] = False
            c_paths[("w0", "overview")].write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "has not been verified"):
                self._compare(canonical, manifest, b_paths, c_paths)
            payload["verification"]["global_coordinates_match"] = True
            c_paths[("w0", "overview")].write_text(json.dumps(payload), encoding="utf-8")
            records, _ = self._compare(canonical, manifest, b_paths, c_paths)
            with self.assertRaisesRegex(ValueError, "more than once"):
                summarize_bc_transition_records(records * 2)

    def test_final_c_artifact_hash_change_and_zero_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, b_paths, c_paths = self._fixture(Path(directory))
            c_path = c_paths[("w0", "overview")]
            c_record = json.loads(c_path.read_text(encoding="utf-8"))
            final_path = Path(c_record["normal_artifacts"]["final_global"])
            final_path.write_text(final_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed after verification"):
                self._compare(canonical, manifest, b_paths, c_paths)
            c_record["normal_artifacts"]["final_global_sha256"] = sha256_file(final_path)
            b_path = b_paths[("w0", "overview")]
            b_record = json.loads(b_path.read_text(encoding="utf-8"))
            b_record["layout"]["transition_edges"] = []
            b_path.write_text(json.dumps(b_record), encoding="utf-8")
            c_record["b_record_sha256"] = sha256_file(b_path)
            c_path.write_text(json.dumps(c_record), encoding="utf-8")
            records, coverage = self._compare(canonical, manifest, b_paths, c_paths)
            self.assertEqual(records[0]["coverage"]["covered_transition_count"], 0)
            self.assertEqual(records[0]["transition_mappings"][0]["status"], "bone_transition_edge_missing")
            self.assertEqual(coverage["uncovered_event_mode_pairs"], 1)
            self.assertIsNone(records[0]["conditions"]["B"]["metrics"]["participant_distance_median"]["value"])
            self.assertAlmostEqual(records[0]["conditions"]["B"]["metrics"]["all_bone_participant_distance_median"]["value"],
                                   8 / ((520 ** 2 + 460 ** 2) ** 0.5 * 12 / 520))

    def test_anisotropic_display_changes_visual_rank(self) -> None:
        transform = DisplayCoordinateTransform(AxisRange(0, 10), AxisRange(0, 10),
                                               PixelViewport(0, 0, 200, 100))
        coordinates = {"anchor": (0, 0), "target": (0, 3), "decoy": (2, 0)}
        metrics = _measure(coordinates, [("anchor", "target", 1)], {"anchor"}, {"target", "decoy"},
                           {"anchor"}, {"target"}, {("anchor", "target"): 1}, transform)
        self.assertEqual(metrics["correspondence_rank"]["value"], 1.0)
        self.assertAlmostEqual(metrics["participant_distance_median"]["value"], 30 / (200 ** 2 + 100 ** 2) ** 0.5)

    def test_missing_true_participant_invalidates_event_rank_and_margin(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical, manifest, b_paths, c_paths = self._fixture(root)
            canonical["communities"].append({"timestamp": 1, "communityId": "outside", "dynamicCommunityId": "d-outside",
                                              "nodeIds": ["x"]})
            canonical["events"][0]["targetCommunityIds"].append("outside")
            (root / "community-transition-graph.json").write_text(json.dumps(canonical), encoding="utf-8")
            b_path = b_paths[("w0", "overview")]
            b_record = json.loads(b_path.read_text(encoding="utf-8"))
            b_record["input_hashes"]["community-transition-graph.json"] = sha256_file(root / "community-transition-graph.json")
            b_path.write_text(json.dumps(b_record), encoding="utf-8")
            c_path = c_paths[("w0", "overview")]
            c_record = json.loads(c_path.read_text(encoding="utf-8"))
            c_record["b_record_sha256"] = sha256_file(b_path)
            c_path.write_text(json.dumps(c_record), encoding="utf-8")
            records, _ = self._compare(canonical, manifest, b_paths, c_paths)
            row = records[0]
            self.assertEqual(row["coverage"]["missing_target_participant_bone_count"], 1)
            for condition in ("B", "C"):
                for metric in ("correspondence_rank", "correspondence_reciprocal_rank", "nonparticipant_separation_margin"):
                    self.assertIsNone(row["conditions"][condition]["metrics"][metric]["value"])
                    self.assertEqual(row["conditions"][condition]["metrics"][metric]["missing_reason"],
                                     "true_participant_outside_bone")

    def test_canonical_input_change_after_verification_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical, manifest, b_paths, c_paths = self._fixture(root)
            source_path = root / "community-transition-graph.json"
            source_path.write_text(source_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no longer matches canonical analysis input"):
                self._compare(canonical, manifest, b_paths, c_paths)

    def test_malformed_bc_jsonl_is_rejected_before_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            canonical, manifest, b_paths, c_paths = self._fixture(root)
            records, _ = self._compare(canonical, manifest, b_paths, c_paths)
            result_path = root / "pairs.jsonl"
            write_comparison_jsonl(records, result_path)
            self.assertEqual(summarize_bc_transition_records(load_comparison_jsonl(result_path))
                             ["by_dataset_mode_event_type"][0]["event_count"], 1)
            invalid = json.loads(result_path.read_text(encoding="utf-8"))
            invalid["transition_mappings"][0]["status"] = "unknown"
            result_path.write_text(json.dumps(invalid) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "mapping status"):
                summarize_bc_transition_records(load_comparison_jsonl(result_path))


if __name__ == "__main__":
    unittest.main()
