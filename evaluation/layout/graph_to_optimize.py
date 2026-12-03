"""Condition-independent graph without positions for subsequent structural optimization."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NodeToOptimize:
    community_id: str
    layout_weight: float


@dataclass(frozen=True)
class EdgeToOptimize:
    source_community_id: str
    target_community_id: str
    weight: int


@dataclass(frozen=True)
class GraphToOptimize:
    communities: tuple[NodeToOptimize, ...]
    structural_edges: tuple[EdgeToOptimize, ...]
