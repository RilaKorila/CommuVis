"""Optimize the shared condition B Global Layout through the final iteration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from evaluation.conditions.shared_window.community_graph import SharedWindowCommunityGraph
from evaluation.datasets.window_inputs import WeightedCommunityEdge
from evaluation.layout.graph_to_optimize import EdgeToOptimize, GraphToOptimize, NodeToOptimize
from evaluation.layout.optimizer import LayoutOptimizationSettings, optimize_layout


@dataclass(frozen=True)
class SharedWindowGlobalLayout:
    initial_coordinates: Mapping[str, tuple[float, float]]
    final_coordinates: Mapping[str, tuple[float, float]]
    structural_edges: tuple[WeightedCommunityEdge, ...]
    transition_edges: tuple[WeightedCommunityEdge, ...]
    transition_weight: float
    adopted_iteration: int


def optimize_shared_window_global_layout(
    graph: SharedWindowCommunityGraph,
    *,
    settings: LayoutOptimizationSettings = LayoutOptimizationSettings(),
) -> SharedWindowGlobalLayout:
    """Use the same five terms as A and retain the transitions with a coefficient of zero."""

    if settings != LayoutOptimizationSettings():
        raise ValueError("condition B must use the fixed normal-run optimizer settings")
    # Pass the window Bone graph to the optimizer also used for A.
    graph_to_optimize = GraphToOptimize(
        communities=tuple(
            NodeToOptimize(community.dynamic_community_id, community.layout_weight)
            for community in graph.communities
        ),
        structural_edges=tuple(
            EdgeToOptimize(edge.source, edge.target, edge.weight)
            for edge in graph.structural_edges
        ),
    )
    final_coordinates = optimize_layout(
        graph_to_optimize, graph.initial_coordinates, settings=settings,
    )
    return SharedWindowGlobalLayout(
        initial_coordinates=dict(graph.initial_coordinates),
        final_coordinates=final_coordinates,
        structural_edges=graph.structural_edges,
        transition_edges=graph.transition_edges,
        transition_weight=0.0,
        adopted_iteration=settings.iterations,
    )
