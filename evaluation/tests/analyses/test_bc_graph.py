from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from evaluation.analyses.bc_graph import _centroid_metrics, measure_graph_views
from evaluation.common.run_metadata import sha256_file
from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport


class BCGraphTest(unittest.TestCase):
    def test_anisotropic_graph_centroid_rank_uses_display_pixels(self) -> None:
        transform = DisplayCoordinateTransform(AxisRange(0, 10), AxisRange(0, 10),
                                               PixelViewport(0, 0, 200, 100))
        metrics = _centroid_metrics(
            [{"id": "a", "community_id": "source", "x": 0, "y": 0}],
            [{"id": "t", "community_id": "target", "x": 0, "y": 3},
             {"id": "d", "community_id": "decoy", "x": 2, "y": 0}],
            {"sourceCommunityIds": ["source"], "targetCommunityIds": ["target"]},
            [{"source_community_id": "source", "target_community_id": "target"}], transform)
        self.assertEqual(metrics["graph_correspondence_rank"]["value"], 1.0)
        self.assertAlmostEqual(metrics["graph_participant_distance_median"]["value"],
                               30 / (200 ** 2 + 100 ** 2) ** 0.5)

    def test_missing_true_graph_participant_invalidates_rank_and_margin(self) -> None:
        transform = DisplayCoordinateTransform(AxisRange(0, 10), AxisRange(0, 10),
                                               PixelViewport(0, 0, 200, 100))
        metrics = _centroid_metrics(
            [{"id": "a", "community_id": "source", "x": 0, "y": 0}],
            [{"id": "t", "community_id": "visible", "x": 0, "y": 3},
             {"id": "d", "community_id": "decoy", "x": 2, "y": 0}],
            {"sourceCommunityIds": ["source"], "targetCommunityIds": ["visible", "hidden"]},
            [{"source_community_id": "source", "target_community_id": "visible"}], transform)
        self.assertIsNotNone(metrics["graph_participant_distance_median"]["value"])
        for name in ("graph_correspondence_rank", "graph_correspondence_reciprocal_rank",
                     "graph_nonparticipant_separation_margin"):
            self.assertIsNone(metrics[name]["value"])
            self.assertEqual(metrics[name]["missing_reason"], "true_participant_not_displayed")

    def test_verified_graph_views_measure_participant_and_full_regions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            b_record = {"layout": {"snapshots": [
                {"timestamp": 0, "nodes": [
                    {"id": "source", "community_id": "s", "x": 0, "y": 0},
                    {"id": "other", "community_id": "o", "x": 4, "y": 0},
                ], "edges": [{"source": "source", "target": "other"}]},
                {"timestamp": 1, "nodes": [
                    {"id": "child", "community_id": "c", "x": 8, "y": 0},
                    {"id": "other", "community_id": "o1", "x": 4, "y": 0},
                ], "edges": [{"source": "child", "target": "other"}]},
            ]}}
            c_paths, c_hashes = {}, {}
            for timestamp, nodes, links in (
                (0, [{"id": "source", "communityId": "s", "x": 0, "y": 0},
                     {"id": "other", "communityId": "o", "x": 8, "y": 0}],
                 [{"source": "source", "target": "other"}]),
                (1, [{"id": "child", "communityId": "c", "x": 2, "y": 0},
                     {"id": "other", "communityId": "o1", "x": 8, "y": 0}],
                 [{"source": "child", "target": "other"}]),
            ):
                path = root / f"graph-{timestamp}.json"
                path.write_text(json.dumps({"nodes": nodes, "links": links}), encoding="utf-8")
                c_paths[str(timestamp)] = str(path)
                c_hashes[str(timestamp)] = sha256_file(path)
            c_record = {"analysis_scope": "global_and_graph", "timestamps": [0, 1],
                        "normal_artifacts": {"graph_views": c_paths, "graph_view_sha256": c_hashes}}
            event = {"sourceTimestamp": 0, "targetTimestamp": 1,
                     "sourceCommunityIds": ["s"], "targetCommunityIds": ["c"]}
            settings = {"display_transform": DisplayCoordinateTransform(
                AxisRange(-2, 10), AxisRange(-6, 6), PixelViewport(0, 0, 520, 460)),
                "marker_diameter_px": 6}
            metrics, display, counts = measure_graph_views(
                event, [{"source_community_id": "s", "target_community_id": "c"}],
                b_record, c_record, **settings)
            self.assertGreater(metrics["B"]["graph_participant_distance_median"]["value"],
                               metrics["C"]["graph_participant_distance_median"]["value"])
            self.assertEqual(metrics["B"]["source_participant_node_overlap_rate"]["denominator"], 0)
            self.assertEqual(metrics["B"]["source_full_node_overlap_rate"]["denominator"], 1)
            self.assertEqual(display["viewport"]["width"], 520)
            self.assertEqual(counts["B"]["source_full"]["displayed_edges"], 1)
            path = Path(c_paths["1"])
            path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "changed after verification"):
                measure_graph_views(event, [], b_record, c_record, **settings)

    def test_global_only_produces_explicit_graph_missing_reason(self) -> None:
        metrics, display, counts = measure_graph_views(
            {}, [], {}, {"analysis_scope": "global_only"},
            display_transform=DisplayCoordinateTransform(
                AxisRange(-2, 10), AxisRange(-6, 6), PixelViewport(0, 0, 520, 460)),
            marker_diameter_px=6)
        self.assertIsNone(display)
        self.assertIsNone(counts)
        self.assertEqual(metrics["B"]["graph_correspondence_rank"]["missing_reason"],
                         "graph_view_replay_unverified")


if __name__ == "__main__":
    unittest.main()
