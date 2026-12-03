import math
import unittest

from evaluation.conditions.independent.community_graph import build_independent_community_graph
from evaluation.conditions.independent.community_layout import generate_community_coordinates
from evaluation.datasets.window_inputs import Snapshot


class GephiForceAtlasRunnerTest(unittest.TestCase):
    def test_normal_gephi_runner_covers_every_community(self) -> None:
        graph = build_independent_community_graph(Snapshot(
            7, {"left": ("a",), "right": ("b",), "isolated": ("c",)},
            (("a", "b"),), ("a", "b", "c"),
        ))
        coordinates = generate_community_coordinates(graph, seed=4)
        self.assertEqual(set(coordinates), {"left", "right", "isolated"})
        self.assertTrue(all(math.isfinite(value) for point in coordinates.values() for value in point))


if __name__ == "__main__":
    unittest.main()
