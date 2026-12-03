from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from evaluation.metrics.run import create_readability_record, write_readability_record


class ReadabilityRunTest(unittest.TestCase):
    def test_a_b_c_sources_share_fixed_display_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            settings.write_text(json.dumps({"x_axis": {"minimum": 0, "maximum": 10},
                                            "y_axis": {"minimum": 0, "maximum": 10},
                                            "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                                            "marker_diameter_px": 6}), encoding="utf-8")
            nodes = [{"id": "a", "community_id": "one", "x": 0, "y": 0},
                     {"id": "b", "community_id": "two", "x": 1, "y": 0}]
            edges = [{"source": "a", "target": "b"}]
            sources = {
                "A": {"schema_version": "independent-layout/v2", "condition": "A", "status": "success",
                      "dataset": "demo", "timestamp": 0,
                      "layout": {"communities": [{"community_id": "one", "node_ids": ["a"]},
                                                 {"community_id": "two", "node_ids": ["b"]}],
                                 "nodes": nodes, "edges": edges}},
                "B": {"schema_version": "shared-window-layout/v1", "condition": "B", "status": "success",
                      "dataset": "demo", "window": "w0", "mode": "m",
                      "layout": {"snapshots": [{"timestamp": 0,
                                                 "communities": [{"community_id": "one", "node_ids": ["a"]},
                                                                 {"community_id": "two", "node_ids": ["b"]}],
                                                 "nodes": nodes, "edges": edges}]}},
                "C": {"nodes": [{**item, "communityId": item["community_id"]} for item in nodes], "links": edges},
            }
            canonical_graph = root / "community-transition-graph.json"
            canonical_graph.write_text(json.dumps({
                "timestamps": [0], "communities": [
                    {"communityId": "one", "timestamp": 0, "nodeIds": ["a"]},
                    {"communityId": "two", "timestamp": 0, "nodeIds": ["b"]},
                ], "transitions": [], "events": [], "metadata": {},
            }), encoding="utf-8")
            results = []
            for condition, payload in sources.items():
                path = root / f"{condition}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                kwargs = {"window": "w0", "mode": "m"} if condition != "A" else {}
                if condition == "C":
                    kwargs["canonical_graph_path"] = canonical_graph
                record = create_readability_record({0: path}, condition=condition, dataset="demo",
                                                   display_settings_path=settings, **kwargs)
                results.append(record["snapshots"][0]["metrics"])
                self.assertEqual(record["display"]["axis_scope"], "fixed-across-conditions")
                output = root / f"{condition}-metrics.json"
                write_readability_record(record, output)
                self.assertTrue(output.is_file())
                with self.assertRaises(FileExistsError):
                    write_readability_record(record, output)
            for metric in results:
                self.assertEqual(metric["actual_crossings"]["denominator"], 0)
                self.assertEqual(metric["node_overlap"]["denominator"], 1)
            self.assertEqual(results[2]["counts"]["excluded_communities_without_displayed_members"], 0)

    def test_optimization_csv_crossing_loss_is_not_used_as_actual_crossing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            settings.write_text(json.dumps({"x_axis": {"minimum": 0, "maximum": 100},
                                            "y_axis": {"minimum": 0, "maximum": 100},
                                            "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                                            "marker_diameter_px": 6}), encoding="utf-8")
            source = root / "a.json"
            source.write_text(json.dumps({
                "schema_version": "independent-layout/v2", "condition": "A", "status": "success", "dataset": "demo", "timestamp": 0,
                "layout": {"nodes": [
                    {"id": "a", "community_id": "one", "x": 10, "y": 10},
                    {"id": "b", "community_id": "one", "x": 90, "y": 90},
                    {"id": "c", "community_id": "two", "x": 10, "y": 90},
                    {"id": "d", "community_id": "two", "x": 90, "y": 10},
                ], "edges": [{"source": "a", "target": "b"}, {"source": "c", "target": "d"}],
                           "communities": [{"community_id": "one", "node_ids": ["a", "b"]},
                                           {"community_id": "two", "node_ids": ["c", "d"]}]},
            }), encoding="utf-8")
            optimization_csv = root / "layout-optimization-metrics.csv"
            optimization_csv.write_text("window_id,iteration,crossing_loss\nw0,200,0\n", encoding="utf-8")
            record = create_readability_record({0: source}, condition="A", dataset="demo",
                                               display_settings_path=settings)
            self.assertEqual(record["snapshots"][0]["metrics"]["actual_crossings"]["count"], 1)
            self.assertNotIn("crossing_loss", json.dumps(record))

    def test_normal_c_uses_production_contract_without_dataset_field(self) -> None:
        contract = (Path(__file__).resolve().parents[3] /
                    "visualizeDynamicGraph/src/test/resources/contracts/window-layout-bundle/community-transition-graph.json")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            settings.write_text(json.dumps({"x_axis": {"minimum": 0, "maximum": 10},
                                            "y_axis": {"minimum": 0, "maximum": 10},
                                            "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                                            "marker_diameter_px": 6}), encoding="utf-8")
            source = root / "graph-0.json"
            source.write_text(json.dumps({"nodes": [
                {"id": "n1", "communityId": "c0", "x": 0, "y": 0},
                {"id": "n2", "communityId": "c0", "x": 1, "y": 0},
            ], "links": [{"source": "n1", "target": "n2"}]}), encoding="utf-8")
            record = create_readability_record({0: source}, condition="C", dataset="demo",
                                               window="w0", mode="overview", display_settings_path=settings,
                                               canonical_graph_path=contract)
            self.assertEqual(record["snapshots"][0]["metrics"]["counts"]["displayed_nodes"], 2)

    def test_comparison_input_rejects_invalid_a_and_b_record_shapes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            settings.write_text(json.dumps({
                "x_axis": {"minimum": 0, "maximum": 10}, "y_axis": {"minimum": 0, "maximum": 10},
                "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                "marker_diameter_px": 6,
            }), encoding="utf-8")
            snapshot = {
                "communities": [{"community_id": "one", "node_ids": ["a"]}],
                "nodes": [{"id": "a", "community_id": "one", "x": 1, "y": 2}],
                "edges": [],
            }
            valid_a = {"schema_version": "independent-layout/v2", "condition": "A", "status": "success",
                       "dataset": "demo", "timestamp": 0, "layout": snapshot}
            valid_b = {"schema_version": "shared-window-layout/v1", "condition": "B", "status": "success",
                       "dataset": "demo", "window": "w0", "mode": "m",
                       "layout": {"snapshots": [{"timestamp": 0, **snapshot}]}}
            cases = (
                ("A", {**valid_a, "schema_version": "old-version"}, "condition A record"),
                ("A", {**valid_a, "layout": {**snapshot, "nodes": [{**snapshot["nodes"][0], "x": "1"}]}}, "nodes[0].x"),
                ("A", {**valid_a, "layout": {**snapshot, "communities": None}}, "communities"),
                ("B", {**valid_b, "schema_version": "old-version"}, "condition B record"),
                ("B", {**valid_b, "layout": {"snapshots": [{"timestamp": 0, **snapshot, "edges": {}}]}}, "edges"),
                ("B", {**valid_b, "layout": {"snapshots": [{"timestamp": 0, **snapshot, "nodes": [
                    {**snapshot["nodes"][0], "community_id": "unknown"}]}]}}, "membership differs"),
                ("B", {**valid_b, "layout": {"snapshots": [{"timestamp": 0, **snapshot,
                    "communities": [*snapshot["communities"], {"community_id": "two", "node_ids": []}],
                    "nodes": [{**snapshot["nodes"][0], "community_id": "two"}]}]}}, "membership differs"),
            )
            source = root / "source.json"
            for condition, payload, error in cases:
                with self.subTest(condition=condition, error=error):
                    source.write_text(json.dumps(payload), encoding="utf-8")
                    kwargs = {"window": "w0", "mode": "m"} if condition == "B" else {}
                    with self.assertRaises(ValueError) as caught:
                        create_readability_record({0: source}, condition=condition, dataset="demo",
                                                  display_settings_path=settings, **kwargs)
                    self.assertIn(error, str(caught.exception))

    def test_comparison_input_rejects_invalid_c_and_display_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings = root / "display.json"
            valid_settings = {
                "x_axis": {"minimum": 0, "maximum": 10}, "y_axis": {"minimum": 0, "maximum": 10},
                "viewport": {"left": 0, "top": 0, "width": 100, "height": 100},
                "marker_diameter_px": 6,
            }
            settings.write_text(json.dumps(valid_settings), encoding="utf-8")
            canonical = root / "canonical.json"
            canonical.write_text(json.dumps({"timestamps": [0], "communities": [
                {"communityId": "one", "timestamp": 0, "nodeIds": ["a"]}]}), encoding="utf-8")
            source = root / "graph-0.json"
            source.write_text(json.dumps({"nodes": [{"id": "a", "communityId": "one", "x": 1}],
                                          "links": []}), encoding="utf-8")
            kwargs = {"condition": "C", "dataset": "demo", "window": "w0", "mode": "m",
                      "display_settings_path": settings, "canonical_graph_path": canonical}
            with self.assertRaisesRegex(ValueError, "nodes\\[0\\].y"):
                create_readability_record({0: source}, **kwargs)
            source.write_text(json.dumps({"nodes": [{"id": "a", "communityId": "one", "x": 1, "y": 2}],
                                          "links": []}), encoding="utf-8")
            settings.write_text(json.dumps({**valid_settings, "marker_diameter_px": "6"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "marker_diameter_px"):
                create_readability_record({0: source}, **kwargs)


if __name__ == "__main__":
    unittest.main()
