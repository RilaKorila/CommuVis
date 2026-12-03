"""Save A/B representative window comparisons to a separate directory."""

from __future__ import annotations

import json
from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import (
    CanonicalTransitionValidationContext, load_window_manifest,
)
from evaluation.analyses.ab_stability import (
    create_ab_pair_records, create_non_event_adjacent_records, summarize_comparison_records,
)
from evaluation.analyses.bc_transition import create_bc_pair_records, summarize_bc_transition_records
from evaluation.analyses.result_jsonl import load_comparison_jsonl, write_comparison_jsonl
from evaluation.common.display_coordinates import PixelViewport


def run_ab_stability(
    layout_root: Path, *, dataset: str, a_paths: dict[int, Path],
    b_paths: dict[tuple[str, str], Path], viewport: PixelViewport, output_directory: Path,
    marker_diameter_px: float = 6.0,
) -> tuple[Path, Path, Path]:
    """Read standard pipeline outputs and saved A/B layouts and aggregate validated JSONL."""

    pair_path = output_directory / "ab-temporal-pairs.jsonl"
    auxiliary_path = output_directory / "ab-temporal-non-event-pairs.jsonl"
    summary_path = output_directory / "ab-temporal-summary.json"
    if pair_path.exists() or auxiliary_path.exists() or summary_path.exists():
        raise FileExistsError("evaluation outputs must not overwrite existing files")
    canonical_graph = CanonicalTransitionValidationContext.load(layout_root).canonical_graph
    manifest = load_window_manifest(layout_root, canonical_graph)
    pairs, coverage = create_ab_pair_records(
        canonical_graph, manifest, dataset=dataset, a_paths=a_paths,
        b_paths=b_paths, viewport=viewport, marker_diameter_px=marker_diameter_px,
    )
    auxiliary_pairs, auxiliary_coverage = create_non_event_adjacent_records(
        canonical_graph, manifest, dataset=dataset, a_paths=a_paths,
        b_paths=b_paths, viewport=viewport, marker_diameter_px=marker_diameter_px,
    )
    write_comparison_jsonl(pairs, pair_path)
    write_comparison_jsonl(auxiliary_pairs, auxiliary_path)
    summary = summarize_comparison_records(load_comparison_jsonl(pair_path))
    summary["coverage"] = coverage
    summary["non_event_adjacent_auxiliary"] = {
        "coverage": auxiliary_coverage,
        "by_dataset_mode": summarize_comparison_records(load_comparison_jsonl(auxiliary_path))["by_dataset_mode"],
        "duplicate_window_occurrences_are_not_independent_runs": True,
    }
    with summary_path.open("x", encoding="utf-8") as output_file:
        json.dump(summary, output_file, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output_file.write("\n")
    return pair_path, auxiliary_path, summary_path


def run_bc_transition(
    layout_root: Path, *, dataset: str, b_paths: dict[tuple[str, str], Path],
    c_paths: dict[tuple[str, str], Path], display_settings_path: Path, output_directory: Path,
) -> tuple[Path, Path]:
    """Save the analysis of transitions in B and C."""

    pair_path = output_directory / "bc-transition-pairs.jsonl"
    summary_path = output_directory / "bc-transition-summary.json"
    if pair_path.exists() or summary_path.exists():
        raise FileExistsError("evaluation outputs must not overwrite existing files")
    canonical_graph = CanonicalTransitionValidationContext.load(layout_root).canonical_graph
    manifest = load_window_manifest(layout_root, canonical_graph)
    pairs, coverage = create_bc_pair_records(
        canonical_graph, manifest, dataset=dataset, b_paths=b_paths, c_paths=c_paths,
        display_settings_path=display_settings_path,
    )
    # Stop before writing output when the aggregation input is inconsistent.
    summarize_bc_transition_records(pairs)
    write_comparison_jsonl(pairs, pair_path)
    summary = summarize_bc_transition_records(load_comparison_jsonl(pair_path))
    summary["coverage"] = coverage
    with summary_path.open("x", encoding="utf-8") as output_file:
        json.dump(summary, output_file, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        output_file.write("\n")
    return pair_path, summary_path
