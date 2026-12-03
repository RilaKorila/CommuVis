"""Build the condition B input from the initial Global Layout and window Bone of the standard run."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, log1p
from typing import Mapping

from evaluation.datasets.window_inputs import WeightedCommunityEdge, WindowInputs


@dataclass(frozen=True)
class SharedWindowCommunity:
    dynamic_community_id: str
    total_member_count: int
    layout_weight: float


@dataclass(frozen=True)
class SharedWindowCommunityGraph:
    window_id: str
    mode: str
    communities: tuple[SharedWindowCommunity, ...]
    structural_edges: tuple[WeightedCommunityEdge, ...]
    transition_edges: tuple[WeightedCommunityEdge, ...]
    initial_coordinates: Mapping[str, tuple[float, float]]


def build_shared_window_community_graph(window_inputs: WindowInputs) -> SharedWindowCommunityGraph:
    """Aggregate sizes and edges across timestamps and share the same initial Bone coordinates as C."""

    bone_ids = set(window_inputs.bone_coordinates)
    if bone_ids != set(window_inputs.bone_layout_weights):
        raise ValueError("Bone coordinates and layout weights must have identical IDs")
    member_counts = {dynamic_id: 0 for dynamic_id in bone_ids}
    timestamp_set = set(window_inputs.timestamps)
    for community in window_inputs.canonical_graph["communities"]:
        if community["timestamp"] in timestamp_set:
            dynamic_id = community["dynamicCommunityId"]
            if dynamic_id in bone_ids:
                member_counts[dynamic_id] += len(community["nodeIds"])
    communities = []
    for dynamic_id in sorted(bone_ids):
        member_count = member_counts[dynamic_id]
        if member_count == 0:
            raise ValueError(f"Bone community has no members in window: {dynamic_id}")
        expected_weight = log1p(member_count)
        if not isclose(window_inputs.bone_layout_weights[dynamic_id], expected_weight, rel_tol=1e-12, abs_tol=1e-12):
            raise ValueError(f"Bone layout weight differs from window size: {dynamic_id}")
        communities.append(SharedWindowCommunity(dynamic_id, member_count, expected_weight))
    for edge in (*window_inputs.structural_edges, *window_inputs.transition_edges):
        if edge.source not in bone_ids or edge.target not in bone_ids or edge.source == edge.target or edge.weight <= 0:
            raise ValueError("Bone edge must join distinct selected communities with positive weight")
    return SharedWindowCommunityGraph(
        window_id=window_inputs.window_id,
        mode=window_inputs.mode,
        communities=tuple(communities),
        structural_edges=window_inputs.structural_edges,
        transition_edges=window_inputs.transition_edges,
        initial_coordinates=dict(window_inputs.bone_coordinates),
    )
