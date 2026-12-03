"""Apply the condition A community centers to every node of the snapshot."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from evaluation.conditions.independent.community_graph import (
    IndependentCommunityGraph,
    build_independent_community_graph,
)
from evaluation.conditions.independent.community_layout import (
    IndependentLayoutSettings,
    generate_community_coordinates,
)
from evaluation.datasets.window_inputs import Snapshot
from evaluation.layout.community_node_placement import place_nodes_in_community
from evaluation.layout.graph_to_optimize import EdgeToOptimize, GraphToOptimize, NodeToOptimize
from evaluation.layout.optimizer import LayoutOptimizationSettings, optimize_layout


@dataclass(frozen=True)
class IndependentSnapshotLayout:
    timestamp: int
    community_graph: IndependentCommunityGraph
    initial_community_coordinates: Mapping[str, tuple[float, float]]
    community_coordinates: Mapping[str, tuple[float, float]]
    node_coordinates: Mapping[str, tuple[float, float]]
    node_community_ids: Mapping[str, str]
    edges: tuple[tuple[str, str], ...]


def layout_snapshot(
    snapshot: Snapshot,
    *,
    seed: int,
    settings: IndependentLayoutSettings = IndependentLayoutSettings(),
    optimization_settings: LayoutOptimizationSettings = LayoutOptimizationSettings(),
) -> IndependentSnapshotLayout:
    """Lay out all communities and nodes using only the snapshot for the requested timestamp."""

    graph = build_independent_community_graph(snapshot)
    initial_community_coordinates = generate_community_coordinates(graph, seed=seed, settings=settings)
    graph_to_optimize = GraphToOptimize(
        communities=tuple(NodeToOptimize(community.community_id, community.layout_weight) for community in graph.communities),
        structural_edges=tuple(
            EdgeToOptimize(edge.source_community_id, edge.target_community_id, edge.weight)
            for edge in graph.structural_edges
        ),
    )
    community_coordinates = optimize_layout(
        graph_to_optimize, initial_community_coordinates, settings=optimization_settings,
    )
    node_coordinates: dict[str, tuple[float, float]] = {}
    node_community_ids: dict[str, str] = {}
    for community in graph.communities:
        center = community_coordinates[community.community_id]
        node_coordinates.update(place_nodes_in_community(community.member_node_ids, center))
        node_community_ids.update({node_id: community.community_id for node_id in community.member_node_ids})
    if set(node_coordinates) != set(snapshot.node_ids):
        raise ValueError("snapshot contains nodes without a local community")
    return IndependentSnapshotLayout(
        snapshot.timestamp,
        graph,
        initial_community_coordinates,
        community_coordinates,
        node_coordinates,
        node_community_ids,
        snapshot.edges,
    )
