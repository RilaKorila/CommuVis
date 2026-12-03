"""Build the layout input for condition A from the original snapshot at one timestamp."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import log1p

from evaluation.datasets.window_inputs import Snapshot


@dataclass(frozen=True)
class CommunityNode:
    community_id: str
    member_node_ids: tuple[str, ...]
    layout_weight: float


@dataclass(frozen=True)
class CommunityStructuralEdge:
    source_community_id: str
    target_community_id: str
    weight: int


@dataclass(frozen=True)
class IndependentCommunityGraph:
    timestamp: int
    communities: tuple[CommunityNode, ...]
    structural_edges: tuple[CommunityStructuralEdge, ...]


def build_independent_community_graph(snapshot: Snapshot) -> IndependentCommunityGraph:
    """Lay out all local communities independently of Bone selection and other timestamps."""

    communities = tuple(
        CommunityNode(community_id, tuple(member_node_ids), log1p(len(member_node_ids)))
        for community_id, member_node_ids in sorted(snapshot.communities.items())
    )
    owner_by_node = {
        node_id: community.community_id
        for community in communities
        for node_id in community.member_node_ids
    }
    structural_weights: Counter[tuple[str, str]] = Counter()
    for source_node_id, target_node_id in snapshot.edges:
        source_community_id = owner_by_node.get(source_node_id)
        target_community_id = owner_by_node.get(target_node_id)
        if not source_community_id or not target_community_id or source_community_id == target_community_id:
            continue
        pair = tuple(sorted((source_community_id, target_community_id)))
        structural_weights[pair] += 1
    structural_edges = tuple(
        CommunityStructuralEdge(source, target, weight)
        for (source, target), weight in sorted(structural_weights.items())
    )
    return IndependentCommunityGraph(snapshot.timestamp, communities, structural_edges)
