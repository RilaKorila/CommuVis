"""Shared rule for positioning member nodes around community centers."""

from __future__ import annotations

from math import cos, pi, sin


NODE_LAYER_DISTANCE = 0.10


def place_nodes_in_community(
    member_node_ids: tuple[str, ...],
    center: tuple[float, float],
) -> dict[str, tuple[float, float]]:
    """Use the same concentric-circle capacities of 6, 18, 36 and so on as LocalLayoutService."""

    if len(member_node_ids) == 1:
        return {member_node_ids[0]: center}
    coordinates: dict[str, tuple[float, float]] = {}
    placed = 0
    layer_index = 0
    while placed < len(member_node_ids):
        cumulative_capacity = 3 * (layer_index + 1) * (layer_index + 2)
        previous_cumulative = 0 if layer_index == 0 else 3 * layer_index * (layer_index + 1)
        layer_capacity = cumulative_capacity - previous_cumulative
        nodes_in_layer = min(layer_capacity, len(member_node_ids) - placed)
        radius = NODE_LAYER_DISTANCE * (layer_index + 1)
        for node_index in range(nodes_in_layer):
            angle = 2 * pi * node_index / nodes_in_layer
            coordinates[member_node_ids[placed + node_index]] = (
                center[0] + cos(angle) * radius,
                center[1] + sin(angle) * radius,
            )
        placed += nodes_in_layer
        layer_index += 1
    return coordinates
