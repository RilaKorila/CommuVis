import argparse
import json
from pathlib import Path

from dashboard_pipeline.dashboard.dashboard_window_artifact_adapter import GraphViewWindowArtifactSourceAdapter
from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName, WindowLayoutCatalog
from dashboard_pipeline.dashboard.dashboard_window_manifest import load_window_manifest
from dashboard_pipeline.dashboard.dashboard_window_section import DashboardWindowSection
from dashboard_pipeline.dashboard.dashboard_interactions import build_dashboard_interaction_script
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value
from dashboard_pipeline.graph.transition_view_model import build_transition_view_model
from dashboard_pipeline.rendering.visualize_alluvial_views_bezier import build_event_aware_alluvial_figure


def render_dashboard(
    pipeline_root: Path,
    mode: str,
    output_html: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    """Generate a Dashboard for the pipeline root and the requested mode."""

    catalog = load_window_manifest(pipeline_root)
    serialized_name = BoneModeSerializedName(mode)
    if serialized_name not in catalog.bone_mode_serialized_names:
        raise ValueError(
            f"{pipeline_root}: manifestに存在しないmodeです: {mode!r}"
        )
    _reject_output_path_inside_pipeline_root(pipeline_root, Path(output_html))
    return _render_pipeline_dashboard(
        Path(pipeline_root),
        catalog,
        serialized_name,
        Path(output_html),
        plotly_js,
    )


def _reject_output_path_inside_pipeline_root(
    pipeline_root: Path,
    output_html: Path,
) -> None:
    """Reject output paths inside the pipeline root to protect the Kotlin artifacts."""

    resolved_pipeline_root = pipeline_root.resolve(strict=False)
    resolved_output_html = output_html.resolve(strict=False)
    try:
        resolved_output_html.relative_to(resolved_pipeline_root)
    except ValueError:
        return
    raise ValueError(
        "output_htmlはKotlin pipeline artifactを保護するためpipeline root外を指定してください: "
        f"{resolved_output_html}"
    )


def _render_pipeline_dashboard(
    pipeline_root: Path,
    catalog: WindowLayoutCatalog,
    mode: BoneModeSerializedName,
    output_html: Path,
    plotly_js: str,
) -> Path:
    """Combine the full-period canonical graph and explicit window bundles into offline HTML."""

    artifact_source = GraphViewWindowArtifactSourceAdapter(pipeline_root, catalog)
    canonical_graph = artifact_source.load_canonical_graph()
    view_model = build_transition_view_model(canonical_graph)
    alluvial_figure = build_event_aware_alluvial_figure(canonical_graph)
    alluvial_figure.update_layout(height=440, margin=dict(l=0, r=0, t=28, b=8))
    alluvial_html = alluvial_figure.to_html(
        full_html=False,
        include_plotlyjs=plotly_include_value(plotly_js),
        config={"displayModeBar": False, "responsive": False},
        div_id="alluvial-view",
    )
    window_section_html = []
    for window in catalog.windows:
        window_bundle = artifact_source.load_window_bundle(window.window_id, mode)
        section = DashboardWindowSection.build(
            window_bundle,
            view_model.identity_colors,
        )
        window_section_html.append(_render_initially_hidden_window_section(section))

    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(
        _render_dashboard_document(
            alluvial_html=alluvial_html,
            window_section_html="".join(window_section_html),
            event_window_payload=_serialize_event_window_payload(
                _build_event_window_payload(canonical_graph, catalog)
            ),
        ),
        encoding="utf-8",
    )
    return output_html


def _render_initially_hidden_window_section(section: DashboardWindowSection) -> str:
    """Hide the window section until a timestamp is selected in the Alluvial View."""

    return section.render().replace(
        '<section class="dashboard-window-section" ',
        '<section class="dashboard-window-section" hidden ',
        1,
    )


def _render_dashboard_document(
    *,
    alluvial_html: str,
    window_section_html: str,
    event_window_payload: str,
) -> str:
    """Build HTML containing the canonical view and the window sections."""

    return f'''<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dynamic Graph Dashboard</title><style>
* {{ box-sizing: border-box; }}
body {{ margin:0; color:#0f172a; background:#eef3f7; font-family:"Helvetica Neue",Arial,sans-serif; }}
.page {{ max-width:1600px; margin:auto; padding:24px; }}
.page-title {{ margin:0 0 24px; font-size:28px; }}
.dashboard {{ display:grid; gap:28px; min-width:0; }} .panel {{ min-width:0; background:white; border:1px solid rgba(15,23,42,.12); border-radius:20px; overflow:hidden; }}
.panel-header {{ padding:18px 22px 0; }} .panel-title {{ margin:0; font-size:18px; }}
.alluvial-body {{ padding:8px 10px 6px; overflow-x:auto; overflow-y:hidden; }}
.alluvial-body .plotly-graph-div {{ min-height:300px; }}
.window-sections {{ overflow-x:auto; overflow-y:hidden; padding:14px 22px 18px; scroll-behavior:smooth; }}
.dashboard-window-section[hidden] {{ display:none !important; }}
.dashboard-window-section {{ display:flex; flex-wrap:nowrap; gap:16px; min-width:100%; width:max-content; }}
.graph-card {{ flex:0 0 clamp(520px, 44vw, 680px); width:clamp(520px, 44vw, 680px); border:1px solid rgba(15,23,42,.1); border-radius:16px; }}
.graph-card-header {{ padding:12px 14px 4px; font-weight:700; }} .graph-card-body {{ padding:0 6px 6px; }}
.graph-card-body .plotly-graph-div {{ width:100% !important; height:460px !important; }}
@media (max-width:720px) {{
  .window-sections {{ padding-inline:12px; }}
  .graph-card {{ flex-basis:88vw; width:88vw; }}
  .graph-card-body .plotly-graph-div {{ height:380px !important; }}
}}
</style></head><body><main class="page">
<header><h1 class="page-title">Dynamic Graph Dashboard</h1></header>
<div class="dashboard"><section class="panel"><div class="panel-header"><h2 class="panel-title">Alluvial View</h2></div><div class="alluvial-body">{alluvial_html}</div></section>
<section class="panel"><div class="panel-header"><h2 class="panel-title">Graph Views</h2></div><div class="window-sections">{window_section_html}</div></section></div>
<script id="dashboard-event-window-payload" type="application/json">{event_window_payload}</script>
<script>{build_dashboard_interaction_script()}</script>
</main></body></html>'''


def _build_event_window_payload(
    canonical_graph: dict,
    catalog: WindowLayoutCatalog,
) -> dict:
    """Return the canonical events and window catalog needed for browser event selection."""

    return {
        "canonicalTimestamps": list(canonical_graph["timestamps"]),
        "windows": [
            {"windowId": window.window_id, "startIndex": window.start_index}
            for window in catalog.windows
        ],
        "events": [
            {
                "eventGroupId": event["eventGroupId"],
                "eventType": event["eventType"],
                "sourceTimestamp": event["sourceTimestamp"],
                "targetTimestamp": event["targetTimestamp"],
                "sourceCommunityIds": event["sourceCommunityIds"],
                "targetCommunityIds": event["targetCommunityIds"],
                "transitionIds": event["transitionIds"],
            }
            for event in canonical_graph["events"]
        ],
    }


def _serialize_event_window_payload(payload: dict) -> str:
    """Serialize data as JSON that can be embedded safely in an HTML script element."""

    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    ).replace(
        ">", "\\u003e"
    ).replace("&", "\\u0026")


def main() -> int:
    parser = argparse.ArgumentParser(description="pipeline artifactからoffline Dashboard HTMLを生成します。")
    parser.add_argument("pipeline_root", type=Path, help="canonical graphとwindow manifestを含むpipeline root")
    parser.add_argument("--mode", required=True, help="window manifestに記載されたBone modeのserializedName")
    parser.add_argument("--output-html", type=Path, required=True, help="出力HTMLファイルパス")
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT,
                        help="inline（既定・offline可）またはcdn")
    args = parser.parse_args()
    print(f"[ok] dashboard -> {render_dashboard(args.pipeline_root, args.mode, args.output_html, args.plotly_js)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
