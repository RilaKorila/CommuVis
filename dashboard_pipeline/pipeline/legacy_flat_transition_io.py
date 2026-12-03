"""Compatibility adapter for callers that use the legacy flat artifact layout."""
# This reader supports the original single-directory artifact format.
from pathlib import Path
from typing import Any

from dashboard_pipeline.pipeline.canonical_transition_io import (
    load_transition_bundle,
    load_transition_graph,
)


def load_legacy_flat_transition_bundle(
    data_directory: Path,
) -> tuple[dict[str, Any], dict[int, dict[str, Any]]]:
    """Read the legacy format with the canonical graph and all projections in one directory."""
    canonical_graph = load_transition_graph(data_directory)
    return load_transition_bundle(
        canonical_directory=data_directory,
        graph_layout_directory=data_directory,
        expected_timestamps=canonical_graph["timestamps"],
    )
