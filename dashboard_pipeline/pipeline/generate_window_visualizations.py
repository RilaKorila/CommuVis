from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from dashboard_pipeline.pipeline.canonical_transition_io import (
    CanonicalTransitionValidationContext,
    load_window_manifest,
)
from dashboard_pipeline.pipeline.compute_layout_conductance import write_conductance_outputs
from dashboard_pipeline.pipeline.visualize_layout_optimization_metrics import (
    render_layout_optimization_metrics,
)
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT
from dashboard_pipeline.graph.transition_view_model import build_transition_view_model
from dashboard_pipeline.rendering.visualize_alluvial_views import convert_to_html as convert_sankey_to_html
from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import convert_to_html as convert_bezier_to_html
from dashboard_pipeline.rendering.visualize_bone_mode_layout_comparison import render_validated_window_bone_mode_layout_comparison
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import convert_json_to_html as convert_graph_json_to_html
from dashboard_pipeline.rendering.visualize_global_debug import convert_global_debug_layouts


@dataclass(frozen=True)
class WindowVisualizationResult:
    graph_view_paths: tuple[Path, ...]
    conductance_paths: tuple[Path, ...]
    global_debug_paths: tuple[Path, ...]
    alluvial_paths: tuple[Path, ...]
    bone_mode_comparison_paths: tuple[Path, ...]
    optimization_metrics_plot_paths: tuple[Path, ...]


def generate_window_visualizations(
    pipeline_root: Path,
    output_root: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> WindowVisualizationResult:
    """Generate Python visualization artifacts for every window and mode declared in the manifest."""
    validation_context = CanonicalTransitionValidationContext.load(pipeline_root)
    canonical_graph = validation_context.canonical_graph
    manifest = load_window_manifest(pipeline_root, canonical_graph)
    identity_colors = build_transition_view_model(canonical_graph).identity_colors

    graph_view_paths: list[Path] = []
    conductance_paths: list[Path] = []
    global_debug_paths: list[Path] = []
    bone_mode_comparison_paths: list[Path] = []
    optimization_metrics_plot_paths: list[Path] = []

    for window in manifest["windows"]:
        mode_directories: dict[str, Path] = {}
        graph_projections_by_mode: dict[str, dict[int, dict]] = {}
        for mode in manifest["boneModes"]:
            relative_layout_path = Path(window["layoutPaths"][mode])
            graph_layout_directory = pipeline_root / relative_layout_path
            try:
                graph_layouts_by_timestamp = validation_context.load_graph_layouts(
                    graph_layout_directory,
                    window["timestamps"],
                )
                mode_directories[mode] = graph_layout_directory
                graph_projections_by_mode[mode] = graph_layouts_by_timestamp
                graph_output_directory = output_root / "graph-view" / relative_layout_path
                for timestamp, graph_projection in graph_layouts_by_timestamp.items():
                    graph_view_paths.append(
                        convert_graph_json_to_html(
                            graph_layout_directory / f"graph-{timestamp}.json",
                            graph_output_directory / f"graph-{timestamp}.html",
                            identity_colors,
                            plotly_js,
                            graph_projection,
                        )
                    )

                conductance_paths.extend(
                    write_conductance_outputs(
                        graph_layouts_by_timestamp,
                        output_root / "conductance" / relative_layout_path,
                    )
                )
                global_debug_paths.extend(
                    convert_global_debug_layouts(
                        graph_layout_directory,
                        output_root / "global-debug" / relative_layout_path,
                    )
                )
            except Exception as error:
                raise RuntimeError(
                    f"window {window['windowId']} mode {mode} のPython可視化生成に失敗しました"
                ) from error
        if len(mode_directories) >= 2:
            try:
                bone_mode_comparison_paths.append(
                    render_validated_window_bone_mode_layout_comparison(
                        canonical_graph=canonical_graph,
                        window=window,
                        mode_directories=mode_directories,
                        graph_projections_by_mode=graph_projections_by_mode,
                        source_path=pipeline_root,
                        output_html=(
                            output_root
                            / "bone-mode-comparison"
                            / "windows"
                            / window["windowId"]
                            / "bone-mode-layout-comparison.html"
                        ),
                        plotly_js=plotly_js,
                    )
                )
            except Exception as error:
                raise RuntimeError(
                    f"window {window['windowId']} のBone mode比較生成に失敗しました"
                ) from error

    alluvial_output_directory = output_root / "alluvial"
    alluvial_paths = (
        convert_sankey_to_html(
            canonical_graph,
            alluvial_output_directory / "alluvial_view.html",
            plotly_js,
        ),
        convert_bezier_to_html(
            canonical_graph,
            alluvial_output_directory / "alluvial_view_bezier.html",
            plotly_js,
        ),
    )
    for mode in manifest["boneModes"]:
        input_csv = pipeline_root / "optimization-metrics" / mode / "layout-optimization-metrics.csv"
        optimization_metrics_plot_paths.append(
            render_layout_optimization_metrics(
                input_csv=input_csv,
                output_html=(
                    output_root
                    / "optimization-metrics"
                    / mode
                    / "layout-optimization-metrics.html"
                ),
                title=f"Layout optimization metrics: {mode}",
                plotly_js=plotly_js,
            )
        )
    return WindowVisualizationResult(
        graph_view_paths=tuple(graph_view_paths),
        conductance_paths=tuple(conductance_paths),
        global_debug_paths=tuple(global_debug_paths),
        alluvial_paths=alluvial_paths,
        bone_mode_comparison_paths=tuple(bone_mode_comparison_paths),
        optimization_metrics_plot_paths=tuple(optimization_metrics_plot_paths),
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "window manifestに従ってGraph View、conductance、global debug、"
            "Bone mode比較、Alluvialを生成します。"
        )
    )
    parser.add_argument("pipeline_root", type=Path)
    parser.add_argument("--output-root", type=Path, default=None)
    parser.add_argument(
        "--plotly-js",
        choices=PLOTLY_JS_CHOICES,
        default=PLOTLY_JS_DEFAULT,
        help="inline（既定・offline可）またはcdn",
    )
    args = parser.parse_args()
    output_root = args.output_root or args.pipeline_root / "python-visualizations"
    result = generate_window_visualizations(args.pipeline_root, output_root, args.plotly_js)
    print(f"[ok] graph views: {len(result.graph_view_paths)}")
    print(f"[ok] conductance artifacts: {len(result.conductance_paths)}")
    print(f"[ok] global debug views: {len(result.global_debug_paths)}")
    print(f"[ok] alluvial views: {len(result.alluvial_paths)}")
    print(f"[ok] bone mode comparisons: {len(result.bone_mode_comparison_paths)}")
    print(f"[ok] optimization metrics plots: {len(result.optimization_metrics_plot_paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
