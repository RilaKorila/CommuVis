"""Artifact source interface for the canonical graph and window bundles used by the Dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Protocol

from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName


CanonicalTransitionGraph = dict[str, Any]
GraphLayout = dict[str, Any]


@dataclass(frozen=True)
class WindowTransitionBundle:
    """Graph Layouts loaded by timestamp for a particular window and Bone mode."""

    window_id: str
    bone_mode_serialized_name: BoneModeSerializedName
    timestamps: tuple[int, ...]
    graph_layouts_by_timestamp: Mapping[int, GraphLayout]


class DashboardWindowArtifactSource(Protocol):
    """Supply the Dashboard with the canonical graph and explicitly selected window bundles."""

    def load_canonical_graph(self) -> CanonicalTransitionGraph:
        """Return the canonical graph for the full period."""

        ...

    def load_window_bundle(
        self,
        window_id: str,
        bone_mode_serialized_name: BoneModeSerializedName,
    ) -> WindowTransitionBundle:
        """Return the loaded bundle for the requested window and Bone mode."""

        ...


class DashboardWindowArtifactNotFoundError(LookupError):
    """Raised when the source lacks a bundle for the requested window and Bone mode."""


class InMemoryDashboardWindowArtifactSource:
    """In-memory source that returns registered artifacts for development and tests."""

    def __init__(
        self,
        canonical_graph: CanonicalTransitionGraph,
        window_bundles: Iterable[WindowTransitionBundle],
    ) -> None:
        self._canonical_graph = canonical_graph
        self._window_bundles: dict[
            tuple[str, BoneModeSerializedName],
            WindowTransitionBundle,
        ] = {}
        for bundle in window_bundles:
            key = (bundle.window_id, bundle.bone_mode_serialized_name)
            if key in self._window_bundles:
                raise ValueError(
                    "window bundle must be unique for window_id and "
                    f"bone_mode_serialized_name: {key!r}"
                )
            self._window_bundles[key] = bundle

    def load_canonical_graph(self) -> CanonicalTransitionGraph:
        """Return the registered canonical graph for the full period."""

        return self._canonical_graph

    def load_window_bundle(
        self,
        window_id: str,
        bone_mode_serialized_name: BoneModeSerializedName,
    ) -> WindowTransitionBundle:
        """Return the registered bundle that exactly matches the window and Bone mode."""

        key = (window_id, bone_mode_serialized_name)
        try:
            return self._window_bundles[key]
        except KeyError as error:
            raise DashboardWindowArtifactNotFoundError(
                f"window bundle is not registered: window_id={window_id!r}, "
                f"bone_mode_serialized_name={bone_mode_serialized_name!r}"
            ) from error
