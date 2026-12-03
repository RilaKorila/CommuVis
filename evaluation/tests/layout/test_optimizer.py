import math
import unittest

from evaluation.layout.graph_to_optimize import EdgeToOptimize, GraphToOptimize, NodeToOptimize
from evaluation.layout.optimizer import LayoutOptimizationSettings, optimize_layout


class LayoutOptimizerTest(unittest.TestCase):
    def test_two_node_one_iteration_matches_kotlin_stress_and_overlap_formula(self) -> None:
        graph = GraphToOptimize(
            (NodeToOptimize("a", math.log1p(1)), NodeToOptimize("b", math.log1p(1))),
            (EdgeToOptimize("a", "b", 1),),
        )
        initial = {"a": (0.0, 0.0), "b": (2.0, 0.0)}
        result = optimize_layout(graph, initial, settings=LayoutOptimizationSettings(iterations=1, learning_rate=0.01))
        distance = math.sqrt(4.0 + 1e-9)
        radius = 1 + 0.3 * math.sqrt(math.log1p(1))
        stress = 0.35 / 2 * 2 * (distance - 1)
        overlap = 5 / 4 * -2 * (2 * radius - distance)
        expected_a = -(0.01 * (stress + overlap) * -1)
        self.assertAlmostEqual(result["a"][0], expected_a, places=9)
        self.assertAlmostEqual(result["b"][0], 2 - expected_a, places=9)
        self.assertEqual(result["a"][1], 0)
        self.assertEqual(result["b"][1], 0)

    def test_all_five_terms_are_finite_on_shared_structural_fixture(self) -> None:
        graph = GraphToOptimize(
            tuple(NodeToOptimize(key, math.log1p(1)) for key in "abcde"),
            tuple(EdgeToOptimize(source, target, 1) for source, target in (
                ("a", "b"), ("a", "c"), ("b", "d"), ("c", "e"),
            )),
        )
        initial = {"a": (0.0, 0.0), "b": (10.0, 10.0), "c": (10.0, -10.0), "d": (20.0, -5.0), "e": (20.0, 5.0)}
        # Reference values obtained by calling OptimizeLayoutService from Java with the same inputs.
        # Include a non-incident edge pair and a node of degree at least two to exercise all five terms.
        expected_after_one = {
            "a": (-0.2822860630309413, 0.0),
            "b": (10.18226577649566, 9.90793045508885),
            "c": (10.18226577649566, -9.90793045508885),
            "d": (19.95887725501657, -4.790123168519536),
            "e": (19.95887725501657, 4.790123168519534),
        }
        one_iteration = optimize_layout(graph, initial, settings=LayoutOptimizationSettings(iterations=1, learning_rate=0.01))
        for node_id, expected in expected_after_one.items():
            for actual_coordinate, expected_coordinate in zip(one_iteration[node_id], expected):
                self.assertAlmostEqual(actual_coordinate, expected_coordinate, delta=1e-8)
        expected_after_200 = {
            "a": (4.773404186235598, 0.0),
            "b": (9.834809821690445, 6.95045150502579),
            "c": (9.834809821691874, -6.95045150503515),
            "d": (18.28702108600333, 9.079681874144683),
            "e": (18.28702108600915, -9.079681874139707),
        }
        result = optimize_layout(graph, initial, settings=LayoutOptimizationSettings(learning_rate=0.01))
        self.assertEqual(set(result), set(initial))
        self.assertTrue(all(math.isfinite(value) for point in result.values() for value in point))
        self.assertNotEqual(result, initial)
        self.assertEqual(result, optimize_layout(graph, initial, settings=LayoutOptimizationSettings(learning_rate=0.01)))
        for node_id, expected in expected_after_200.items():
            for actual_coordinate, expected_coordinate in zip(result[node_id], expected):
                self.assertAlmostEqual(actual_coordinate, expected_coordinate, delta=1e-8)

    def test_requires_every_optimization_community(self) -> None:
        graph = GraphToOptimize((NodeToOptimize("a", math.log1p(1)),), ())
        with self.assertRaisesRegex(ValueError, "every optimization community"):
            optimize_layout(graph, {})
