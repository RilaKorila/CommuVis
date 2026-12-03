"""Connect the Graph View artifact loader to the Dashboard artifact source interface."""

from __future__ import annotations

from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import CanonicalTransitionValidationContext
from dashboard_pipeline.dashboard.dashboard_window_artifact_source import (
    CanonicalTransitionGraph,
    WindowTransitionBundle,
)
from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowLayoutCatalog,
)
from dashboard_pipeline.dashboard.dashboard_window_paths import resolve_window_layout_directory


class GraphViewWindowArtifactSourceAdapter:
    """Validate pipeline artifacts with the Graph View loader and supply them to the Dashboard."""

    def __init__(
        self,
        pipeline_root: Path,
        catalog: WindowLayoutCatalog,
    ) -> None:
        self._pipeline_root = Path(pipeline_root)
        self._catalog = catalog
        self._validation_context: CanonicalTransitionValidationContext | None = None

    def load_canonical_graph(self) -> CanonicalTransitionGraph:
        """Return the canonical graph for the full period from the pipeline root."""

        return self._load_validation_context().canonical_graph

    def load_window_bundle(
        self,
        window_id: str,
        bone_mode_serialized_name: BoneModeSerializedName,
    ) -> WindowTransitionBundle:
        """Load and return the Graph Layout for a window explicitly listed in the catalog."""

        graph_layout_directory = resolve_window_layout_directory(
            self._pipeline_root,
            self._catalog,
            window_id,
            bone_mode_serialized_name,
        )
        window = next(
            window
            for window in self._catalog.windows
            if window.window_id == window_id
        )
        graph_layouts_by_timestamp = self._load_validation_context().load_graph_layouts(
            graph_layout_directory,
            window.timestamps,
        )
        return WindowTransitionBundle(
            window_id=window.window_id,
            bone_mode_serialized_name=bone_mode_serialized_name,
            timestamps=window.timestamps,
            graph_layouts_by_timestamp=graph_layouts_by_timestamp,
        )

    def _load_validation_context(self) -> CanonicalTransitionValidationContext:
        if self._validation_context is None:
            self._validation_context = CanonicalTransitionValidationContext.load(
                self._pipeline_root
            )
        return self._validation_context
