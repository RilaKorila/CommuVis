from __future__ import annotations

import unittest

from evaluation.common.display_coordinates import AxisRange, DisplayCoordinateTransform, PixelViewport
from evaluation.metrics.graph_readability import measure_graph_readability


TRANSFORM = DisplayCoordinateTransform(AxisRange(0, 100), AxisRange(0, 100), PixelViewport(0, 0, 100, 100))


def node(node_id: str, x: float, y: float, community: str = "one") -> dict:
    return {"id": node_id, "x": x, "y": 100 - y, "community_id": community}


def edge(source: str, target: str) -> dict:
    return {"source": source, "target": target}


class GraphReadabilityTest(unittest.TestCase):
    def test_crossing_is_drawing_geometry_not_optimization_loss(self) -> None:
        nodes = [node("a", 10, 10), node("b", 90, 90), node("c", 10, 90), node("d", 90, 10)]
        result = measure_graph_readability(nodes, [edge("a", "b"), edge("c", "d")], TRANSFORM)
        self.assertEqual(result["actual_crossings"]["count"], 1)
        self.assertEqual(result["actual_crossings"]["value"], 1)
        self.assertNotIn("crossing_loss", result)
        self.assertEqual(result["structural_stress"]["denominator"], 2)

    def test_touch_collinear_and_shared_endpoint_are_not_crossings(self) -> None:
        nodes = [node("a", 0, 0), node("b", 20, 0), node("c", 10, 0), node("d", 30, 0),
                 node("e", 20, 10), node("f", 20, 0)]
        result = measure_graph_readability(nodes, [edge("a", "b"), edge("c", "d"), edge("e", "f"), edge("a", "e")], TRANSFORM)
        self.assertEqual(result["actual_crossings"]["count"], 0)
        self.assertGreaterEqual(result["actual_crossings"]["collinear_overlap_count"], 1)
        self.assertGreaterEqual(result["actual_crossings"]["touch_count"], 1)

    def test_overlap_edge_length_angle_and_stress(self) -> None:
        nodes = [node("a", 0, 0, "a"), node("b", 3, 0, "b"), node("c", 0, 4, "c")]
        result = measure_graph_readability(nodes, [edge("a", "b"), edge("a", "c"), edge("x", "a")], TRANSFORM)
        self.assertEqual(result["node_overlap"]["count"], 3)
        self.assertEqual(result["node_overlap"]["denominator"], 3)
        self.assertEqual(result["community_envelope_overlap"]["count"], 3)
        self.assertAlmostEqual(result["edge_length"]["median"], 3.5 / 2 ** 0.5 / 100)
        self.assertAlmostEqual(result["incident_edge_angle"]["p10_degrees"], 90)
        self.assertEqual(result["structural_stress"]["denominator"], 3)
        self.assertEqual(result["counts"]["excluded_edges_missing_endpoint"], 1)

    def test_missing_denominators_and_exclusions_are_explicit(self) -> None:
        result = measure_graph_readability([node("a", 0, 0)], [edge("a", "a"), edge("a", "missing")], TRANSFORM)
        for key in ("actual_crossings", "node_overlap", "community_envelope_overlap", "incident_edge_angle", "structural_stress"):
            self.assertIsNone(result[key]["value"] if "value" in result[key] else result[key]["p10_degrees"])
            self.assertIsNotNone(result[key]["missing_reason"])
        self.assertEqual(result["counts"]["excluded_self_loops"], 1)
        self.assertEqual(result["counts"]["excluded_edges_missing_endpoint"], 1)

    def test_zero_length_edges_are_excluded_from_angles(self) -> None:
        nodes = [node("a", 0, 0), node("b", 0, 0), node("c", 10, 0)]
        result = measure_graph_readability(nodes, [edge("a", "b"), edge("a", "c")], TRANSFORM)
        self.assertEqual(result["counts"]["excluded_zero_length_edges_from_angles"], 1)
        self.assertIsNone(result["incident_edge_angle"]["p10_degrees"])

    def test_zero_length_edge_pair_is_in_denominator_but_not_crossing(self) -> None:
        nodes = [node("a", 0, 0), node("b", 0, 0), node("c", -10, 0), node("d", 10, 0)]
        result = measure_graph_readability(nodes, [edge("a", "b"), edge("c", "d")], TRANSFORM)
        self.assertEqual(result["actual_crossings"]["denominator"], 1)
        self.assertEqual(result["actual_crossings"]["value"], 0)
        self.assertEqual(result["actual_crossings"]["touch_count"], 0)
        self.assertEqual(result["counts"]["noncrossing_edge_pairs_zero_length"], 1)

    def test_community_without_displayed_members_is_counted(self) -> None:
        result = measure_graph_readability([node("a", 0, 0)], [], TRANSFORM,
                                           declared_community_ids={"one", "other"})
        self.assertEqual(result["counts"]["excluded_communities_without_displayed_members"], 1)


if __name__ == "__main__":
    unittest.main()
