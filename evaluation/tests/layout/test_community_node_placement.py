"""Verify the shared rule for placing nodes within communities."""

import math
import unittest

from evaluation.layout.community_node_placement import place_nodes_in_community


class CommunityNodePlacementTest(unittest.TestCase):
    def test_uses_local_layout_ring_capacity_and_radius(self) -> None:
        nodes = tuple(f"n{index}" for index in range(19))
        coordinates = place_nodes_in_community(nodes, (2.0, 3.0))
        self.assertEqual(coordinates["n0"], (2.1, 3.0))
        self.assertEqual(coordinates["n6"], (2.2, 3.0))
        self.assertTrue(math.isclose(math.dist(coordinates["n5"], (2, 3)), 0.1))
        self.assertTrue(math.isclose(math.dist(coordinates["n17"], (2, 3)), 0.2))
        self.assertEqual(coordinates["n18"], (2.3, 3.0))
        self.assertEqual(place_nodes_in_community(("only",), (2.0, 3.0)), {"only": (2.0, 3.0)})


if __name__ == "__main__":
    unittest.main()
