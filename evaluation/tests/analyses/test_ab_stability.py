from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analyses.ab_stability import (
    create_ab_pair_records, create_non_event_adjacent_records, summarize_comparison_records,
)
from evaluation.common.display_coordinates import PixelViewport


class ABStabilityTest(unittest.TestCase):
    def _fixture(self, root: Path) -> tuple[dict, dict, dict[int, Path], dict[tuple[str, str], Path]]:
        timestamps = list(range(6))
        canonical = {
            "timestamps": timestamps,
            "communities": [
                {"timestamp": timestamp, "communityId": f"c{index}-{timestamp}",
                 "dynamicCommunityId": f"d{index}", "nodeIds": [f"n{index}"]}
                for timestamp in timestamps for index in range(3)
            ],
            "events": [{"eventGroupId": "event-1", "eventType": "split", "sourceTimestamp": 1,
                        "targetTimestamp": 2, "sourceCommunityIds": ["c0-1"],
                        "targetCommunityIds": ["c0-2", "c2-2"]}],
        }
        manifest = {"boneModes": ["overview"], "windows": [
            {"windowId": "w0", "startIndex": 0, "timestamps": timestamps[:5],
             "containedEventGroupIds": ["event-1"]},
            {"windowId": "w1", "startIndex": 1, "timestamps": timestamps[1:],
             "containedEventGroupIds": ["event-1"]},
        ]}
        optimizer = {"iterations": 200, "learning_rate": 0.01,
                     "weights": {"stress": 0.35, "ideal_edge_length": 5000.0,
                                 "angular": 1750.0, "crossing": 0.18, "overlap": 5.0, "transition": 0.0},
                     "boundary_learning_rate": 0.01, "angular_delta": 0.001,
                     "adoption_rule": "final_iteration"}
        a_paths = {}
        b_snapshots = []
        for timestamp in timestamps:
            a_communities = [{"community_id": f"c{index}-{timestamp}", "node_ids": [f"n{index}"],
                              "x": index * 30 + (timestamp * 10 if index == 0 else 0), "y": index * 20}
                             for index in range(3)]
            a_nodes = [{"id": f"n{index}", "community_id": f"c{index}-{timestamp}",
                        "x": community["x"], "y": community["y"]}
                       for index, community in enumerate(a_communities)]
            a_record = {"schema_version": "independent-layout/v2", "condition": "A", "dataset": "demo",
                        "timestamp": timestamp, "window": None, "mode": None, "status": "success", "seed": 3,
                        "commit": "a-commit", "missing_reason": None,
                        "optimizer": {"structural_optimization": optimizer},
                        "layout": {"communities": a_communities, "nodes": a_nodes,
                                                     "edges": [{"source": "n0", "target": "n1"}]}}
            path = root / f"a-{timestamp}.json"
            path.write_text(json.dumps(a_record), encoding="utf-8")
            a_paths[timestamp] = path
            b_communities = [{"community_id": f"c{index}-{timestamp}", "dynamic_community_id": f"d{index}",
                              "node_ids": [f"n{index}"], "x": index * 30, "y": index * 20}
                             for index in range(3)]
            b_nodes = [{"id": f"n{index}", "community_id": f"c{index}-{timestamp}",
                        "dynamic_community_id": f"d{index}", "x": index * 30, "y": index * 20}
                       for index in range(3)]
            b_snapshots.append({"timestamp": timestamp, "communities": b_communities, "nodes": b_nodes,
                                "edges": [{"source": "n0", "target": "n1"}]})
        b_record = {"schema_version": "shared-window-layout/v1", "condition": "B", "dataset": "demo",
                    "window": "w1", "mode": "overview", "status": "success", "fallback_seed": 4,
                    "commit": "b-commit", "missing_reason": None, "optimizer": optimizer,
                    "layout": {"transition_weight": 0.0, "communities": [
                        {"dynamic_community_id": "d0"}, {"dynamic_community_id": "d1"}],
                        "snapshots": b_snapshots[1:]}}
        b_path = root / "b-w1.json"
        b_path.write_text(json.dumps(b_record), encoding="utf-8")
        return canonical, manifest, a_paths, {("w1", "overview"): b_path}

    def test_representative_window_bone_coverage_and_paired_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, a_paths, b_paths = self._fixture(Path(directory))
            records, coverage = create_ab_pair_records(
                canonical, manifest, dataset="demo", a_paths=a_paths, b_paths=b_paths,
                viewport=PixelViewport(0, 0, 100, 100))
            self.assertEqual(len(records), 1)
            row = records[0]
            self.assertEqual(row["window"], "w1")
            self.assertEqual(row["coverage"]["eligible_dynamic_community_ids"], ["d0", "d1"])
            self.assertEqual(row["coverage"]["excluded_bone_outside_dynamic_ids"], ["d2"])
            self.assertEqual(row["coverage"]["inherited_participant_dynamic_ids"], ["d0"])
            self.assertEqual(row["coverage"]["new_participant_dynamic_ids"], ["d2"])
            self.assertEqual(row["coverage"]["new_participant_movement_missing_reason"], "no_prior_dynamic_id")
            self.assertEqual(row["conditions"]["A"]["metrics"]["inherited_participant_centroid_movement"]
                             ["denominator"], 1)
            self.assertEqual(coverage["excluded_duplicate_window_occurrences"], 1)
            self.assertGreater(row["paired_differences"]["community_centroid_movement"]["value"], 0)
            self.assertIsNone(row["paired_differences"]["rigid_alignment_residual"]["value"])
            self.assertIn("source_bone_actual_crossing_rate", row["conditions"]["A"]["metrics"])
            self.assertIn("target_full_node_overlap_rate", row["conditions"]["B"]["metrics"])
            self.assertEqual(row["display"]["marker_diameter_px"], 6.0)
            summary = summarize_comparison_records(records)
            metric = summary["by_dataset_mode"][0]["metrics"]["community_centroid_movement"]
            self.assertEqual(metric["improved_count"], 1)
            self.assertEqual(metric["worst_examples"][0]["event_group_id"], "event-1")
            self.assertEqual(summary["by_dataset_mode"][0]["metrics"]["source_bone_edge_length_median"]
                             ["preferred_direction"], "descriptive")
            with self.assertRaisesRegex(ValueError, "more than once"):
                summarize_comparison_records(records * 2)

    def test_non_event_adjacent_pairs_are_separate_from_primary_events(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, a_paths, b_paths = self._fixture(Path(directory))
            records, coverage = create_non_event_adjacent_records(
                canonical, manifest, dataset="demo", a_paths=a_paths, b_paths=b_paths,
                viewport=PixelViewport(0, 0, 100, 100))
            self.assertEqual({(row["source_timestamp"], row["target_timestamp"]) for row in records},
                             {(2, 3), (3, 4), (4, 5)})
            self.assertTrue(all(row["analysis_scope"] == "non_event_adjacent" for row in records))
            self.assertEqual(coverage["total_canonical_events"], 4)
            self.assertEqual(coverage["selected_representative_events"], 4)
            self.assertEqual(coverage["comparison_exclusions"]["b_record_missing"], 1)

    def test_b_c_rows_cannot_enter_a_b_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, a_paths, b_paths = self._fixture(Path(directory))
            records, _ = create_ab_pair_records(canonical, manifest, dataset="demo", a_paths=a_paths,
                                                b_paths=b_paths, viewport=PixelViewport(0, 0, 100, 100))
            record = records[0]
            record["conditions"]["C"] = record["conditions"].pop("A")
            with self.assertRaisesRegex(ValueError, "conditions A and B"):
                summarize_comparison_records([record])

    def test_membership_mismatch_is_rejected_before_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, a_paths, b_paths = self._fixture(Path(directory))
            path = a_paths[1]
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["layout"]["nodes"][0]["community_id"] = "c1-1"
            path.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "node community ID differs"):
                create_ab_pair_records(canonical, manifest, dataset="demo", a_paths=a_paths, b_paths=b_paths,
                                       viewport=PixelViewport(0, 0, 100, 100))

    def test_optimizer_mismatch_is_rejected_and_failed_run_is_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            canonical, manifest, a_paths, b_paths = self._fixture(Path(directory))
            b_path = b_paths[("w1", "overview")]
            b_record = json.loads(b_path.read_text(encoding="utf-8"))
            b_record["optimizer"]["weights"]["stress"] = 0.5
            b_path.write_text(json.dumps(b_record), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "optimizer settings differ"):
                create_ab_pair_records(canonical, manifest, dataset="demo", a_paths=a_paths, b_paths=b_paths,
                                       viewport=PixelViewport(0, 0, 100, 100))
            b_record["status"] = "failed"
            b_record["missing_reason"] = "ValueError: failed layout"
            b_record["layout"] = None
            b_path.write_text(json.dumps(b_record), encoding="utf-8")
            records, coverage = create_ab_pair_records(canonical, manifest, dataset="demo", a_paths=a_paths,
                                                       b_paths=b_paths, viewport=PixelViewport(0, 0, 100, 100))
            self.assertEqual(records, [])
            self.assertEqual(coverage["comparison_exclusions"], {"b_run_failed": 1})


if __name__ == "__main__":
    unittest.main()
