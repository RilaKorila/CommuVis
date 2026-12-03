"""Apply one condition B Global Layout to every snapshot in the window."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, pi, sin
import random
from typing import Mapping

from evaluation.conditions.shared_window.global_layout import SharedWindowGlobalLayout
from evaluation.datasets.window_inputs import WindowInputs
from evaluation.layout.community_node_placement import place_nodes_in_community


@dataclass(frozen=True)
class SharedWindowSnapshotLayout:
    timestamp: int
    community_coordinates: Mapping[str, tuple[float, float]]
    community_fallbacks: Mapping[str, str]
    node_coordinates: Mapping[str, tuple[float, float]]
    node_community_ids: Mapping[str, str]
    node_dynamic_community_ids: Mapping[str, str]
    edges: tuple[tuple[str, str], ...]


def layout_shared_window_snapshots(
    window_inputs: WindowInputs,
    global_layout: SharedWindowGlobalLayout,
    *,
    fallback_seed: int,
) -> tuple[SharedWindowSnapshotLayout, ...]:
    """Prefer Bone coordinates, then the preceding coordinates for the same dynamic ID, then a perturbed centroid."""

    if type(fallback_seed) is not int:
        raise ValueError("fallback seed must be an integer")
    if set(global_layout.final_coordinates) != set(window_inputs.bone_coordinates):
        raise ValueError("Global Layout and window Bone must contain the same communities")
    dynamic_id_by_local = {
        (community["timestamp"], community["communityId"]): community["dynamicCommunityId"]
        for community in window_inputs.canonical_graph["communities"]
        if community["timestamp"] in window_inputs.timestamps
    }
    random_generator = random.Random(fallback_seed)
    previous_coordinates: dict[str, tuple[float, float]] = {}
    layouts = []
    for timestamp in window_inputs.timestamps:
        snapshot = window_inputs.snapshots[timestamp]
        community_coordinates = {}
        community_fallbacks = {}
        node_coordinates = {}
        node_community_ids = {}
        node_dynamic_community_ids = {}
        current_coordinates: dict[str, tuple[float, float]] = {}
        for community_id, member_node_ids in snapshot.communities.items():
            dynamic_id = dynamic_id_by_local[(timestamp, community_id)]
            if dynamic_id in global_layout.final_coordinates:
                center = global_layout.final_coordinates[dynamic_id]
                source = "bone"
            elif dynamic_id in previous_coordinates:
                center = previous_coordinates[dynamic_id]
                source = "previous_timestamp"
            else:
                # The standard Global Layout stores edges whose endpoints are both in the Bone.
                # The existing artifacts therefore provide no structural anchors for other communities.
                # Use the same centroid perturbation of radius 0.2 as the no-anchor branch of LocalLayoutService.
                if not global_layout.final_coordinates:
                    raise ValueError("Bone is empty; fallback centroid cannot be computed")
                centroid_x = sum(point[0] for point in global_layout.final_coordinates.values()) / len(global_layout.final_coordinates)
                centroid_y = sum(point[1] for point in global_layout.final_coordinates.values()) / len(global_layout.final_coordinates)
                angle = random_generator.random() * 2 * pi
                radius = random_generator.random() * 0.2
                center = (centroid_x + radius * cos(angle), centroid_y + radius * sin(angle))
                source = "centroid_jitter"
            community_coordinates[community_id] = center
            community_fallbacks[community_id] = source
            current_coordinates[dynamic_id] = center
            for node_id, coordinates in place_nodes_in_community(member_node_ids, center).items():
                node_coordinates[node_id] = coordinates
                node_community_ids[node_id] = community_id
                node_dynamic_community_ids[node_id] = dynamic_id
        if set(node_coordinates) != set(snapshot.node_ids):
            raise ValueError(f"timestamp {timestamp}: snapshot has nodes without a community")
        previous_coordinates = current_coordinates
        layouts.append(SharedWindowSnapshotLayout(
            timestamp, community_coordinates, community_fallbacks,
            node_coordinates, node_community_ids, node_dynamic_community_ids, snapshot.edges,
        ))
    return tuple(layouts)
