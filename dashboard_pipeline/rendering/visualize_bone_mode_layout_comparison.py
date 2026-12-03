import argparse
import json
import math
from html import escape
from pathlib import Path
from typing import Any

import plotly.graph_objects as go

from dashboard_pipeline.pipeline.canonical_transition_io import (
    CanonicalTransitionValidationContext,
    load_window_manifest,
)
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value
from dashboard_pipeline.graph.transition_view_model import build_transition_view_model
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


def resolve_window_mode_directories(
    pipeline_root: Path,
    manifest: dict[str, Any],
    window_id: str,
) -> tuple[dict[str, Any], dict[str, Path]]:
    """Resolve mode directories for the same manifest window in a deterministic order."""
    matching_windows = [window for window in manifest["windows"] if window["windowId"] == window_id]
    if len(matching_windows) != 1:
        raise ValueError(f"manifestにwindow IDがありません: {window_id}")
    window = matching_windows[0]
    mode_directories = {
        mode: pipeline_root / window["layoutPaths"][mode]
        for mode in manifest["boneModes"]
    }
    if len(mode_directories) < 2:
        raise ValueError(
            f"比較には同一windowの2種類以上のbone modeが必要です: {window_id}"
        )
    return window, mode_directories


def normalize_positions(nodes: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Normalize node coordinates to the unit square within each mode."""
    if not nodes:
        return {}
    x_values = [float(node["x"]) for node in nodes]
    y_values = [float(node["y"]) for node in nodes]
    min_x, max_x = min(x_values), max(x_values)
    min_y, max_y = min(y_values), max(y_values)
    width = max_x - min_x
    height = max_y - min_y
    positions: dict[str, tuple[float, float]] = {}
    for node in nodes:
        normalized_x = 0.5 if width == 0 else (float(node["x"]) - min_x) / width
        normalized_y = 0.5 if height == 0 else (float(node["y"]) - min_y) / height
        positions[str(node["id"])] = (normalized_x, normalized_y)
    return positions


def calculate_timestamp_difference(
    baseline_graph: dict[str, Any],
    compare_graph: dict[str, Any],
) -> dict[str, Any]:
    """Return the difference between two Graph View projections at the same timestamp."""
    baseline_positions = normalize_positions(list(baseline_graph["nodes"]))
    compare_positions = normalize_positions(list(compare_graph["nodes"]))
    baseline_node_ids = set(baseline_positions)
    compare_node_ids = set(compare_positions)
    shared_node_ids = sorted(baseline_node_ids & compare_node_ids)
    rows = []
    for node_id in shared_node_ids:
        baseline_x, baseline_y = baseline_positions[node_id]
        compare_x, compare_y = compare_positions[node_id]
        dx = compare_x - baseline_x
        dy = compare_y - baseline_y
        rows.append({
            "nodeId": node_id,
            "baselineX": baseline_x,
            "baselineY": baseline_y,
            "compareX": compare_x,
            "compareY": compare_y,
            "dx": dx,
            "dy": dy,
            "distance": math.hypot(dx, dy),
        })
    rows.sort(key=lambda row: (-row["distance"], row["nodeId"]))
    distances = [row["distance"] for row in rows]
    return {
        "sharedNodeCount": len(shared_node_ids),
        "baselineOnlyNodeCount": len(baseline_node_ids - compare_node_ids),
        "compareOnlyNodeCount": len(compare_node_ids - baseline_node_ids),
        "meanDisplacement": sum(distances) / len(distances) if distances else 0.0,
        "maxDisplacement": max(distances) if distances else 0.0,
        "nodeDisplacements": rows,
    }


def communities_by_timestamp(transition_graph: dict[str, Any]) -> dict[int, list[dict[str, Any]]]:
    """Return the communities of the canonical graph grouped by timestamp."""
    communities: dict[int, list[dict[str, Any]]] = {
        int(timestamp): [] for timestamp in transition_graph["timestamps"]
    }
    for community in transition_graph["communities"]:
        communities.setdefault(int(community["timestamp"]), []).append(community)
    return communities


def event_participant_community_ids_by_timestamp(
    transition_graph: dict[str, Any],
    contained_event_group_ids: set[str] | None = None,
) -> dict[int, set[str]]:
    """Return participating community IDs by timestamp for events in the selected window."""
    participants: dict[int, set[str]] = {
        int(timestamp): set() for timestamp in transition_graph["timestamps"]
    }
    for event in transition_graph["events"]:
        if (
            contained_event_group_ids is not None
            and str(event["eventGroupId"]) not in contained_event_group_ids
        ):
            continue
        source_timestamp = int(event["sourceTimestamp"])
        target_timestamp = int(event["targetTimestamp"])
        participants.setdefault(source_timestamp, set()).update(
            str(community_id) for community_id in event["sourceCommunityIds"]
        )
        participants.setdefault(target_timestamp, set()).update(
            str(community_id) for community_id in event["targetCommunityIds"]
        )
    return participants


def selected_bone_dynamic_ids(global_layout: dict[str, Any]) -> set[str]:
    """Return the dynamic community IDs selected for the Bone in the global layout."""
    return {str(node["id"]) for node in global_layout["nodes"]}


def calculate_mode_timestamp_metrics(
    transition_graph: dict[str, Any],
    selected_dynamic_ids: set[str],
    timestamps: list[int],
    contained_event_group_ids: set[str] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Return timestamp coverage metrics for each mode."""
    communities_by_time = communities_by_timestamp(transition_graph)
    event_participants_by_time = event_participant_community_ids_by_timestamp(
        transition_graph,
        contained_event_group_ids,
    )
    event_participant_coverage = []
    bone_community_coverage = []
    for timestamp in timestamps:
        communities = communities_by_time.get(timestamp, [])
        dynamic_id_by_community_id = {
            str(community["communityId"]): str(community["dynamicCommunityId"])
            for community in communities
        }
        participant_ids = event_participants_by_time.get(timestamp, set())
        covered_participant_count = sum(
            1 for community_id in participant_ids
            if dynamic_id_by_community_id.get(community_id) in selected_dynamic_ids
        )
        event_participant_coverage.append({
            "timestamp": timestamp,
            "value": covered_participant_count / len(participant_ids) if participant_ids else 0.0,
            "coveredCount": covered_participant_count,
            "totalCount": len(participant_ids),
        })

        covered_community_count = sum(
            1 for community in communities
            if str(community["dynamicCommunityId"]) in selected_dynamic_ids
        )
        bone_community_coverage.append({
            "timestamp": timestamp,
            "value": covered_community_count / len(communities) if communities else 0.0,
            "coveredCount": covered_community_count,
            "totalCount": len(communities),
        })

    return {
        "eventParticipantCoverage": event_participant_coverage,
        "boneCommunityCoverage": bone_community_coverage,
    }


def build_pair_metric_series(
    summaries: dict[str, dict[str, dict[str, dict[str, Any]]]],
    modes: list[str],
    timestamps: list[int],
) -> dict[str, dict[str, list[dict[str, float | int]]]]:
    """Return the displacement series by timestamp for each pair of modes."""
    by_pair: dict[str, dict[str, list[dict[str, float | int]]]] = {}
    for baseline_index, baseline_mode in enumerate(modes):
        for compare_mode in modes[baseline_index + 1:]:
            pair_label = f"{baseline_mode} vs {compare_mode}"
            mean_series = []
            max_series = []
            for timestamp in timestamps:
                summary = summaries[baseline_mode][compare_mode][str(timestamp)]
                mean_series.append({"timestamp": timestamp, "value": summary["meanDisplacement"]})
                max_series.append({"timestamp": timestamp, "value": summary["maxDisplacement"]})
            by_pair[pair_label] = {
                "meanNormalizedDisplacement": mean_series,
                "maxNormalizedDisplacement": max_series,
            }
    return by_pair


def build_global_layout_figure(global_layout: dict[str, Any], title: str) -> go.Figure:
    """Build a Bone figure from the before and after global layout JSON."""
    nodes = list(global_layout["nodes"])
    positions = {str(node["id"]): (float(node["x"]), float(node["y"])) for node in nodes}

    def edge_trace(links: list[dict[str, Any]], name: str, color: str, width: float) -> go.Scatter:
        edge_x: list[float | None] = []
        edge_y: list[float | None] = []
        for link in links:
            source = str(link["source"])
            target = str(link["target"])
            if source not in positions or target not in positions:
                continue
            source_x, source_y = positions[source]
            target_x, target_y = positions[target]
            edge_x += [source_x, target_x, None]
            edge_y += [source_y, target_y, None]
        return go.Scatter(
            x=edge_x,
            y=edge_y,
            mode="lines",
            name=name,
            hoverinfo="skip",
            line=dict(color=color, width=width),
        )

    scores = [float(node.get("score", 0.0)) for node in nodes]
    node_trace = go.Scatter(
        x=[float(node["x"]) for node in nodes],
        y=[float(node["y"]) for node in nodes],
        mode="markers",
        name="meta node",
        customdata=[
            {"kind": "graph-nodes", "nodeId": str(node["id"])}
            for node in nodes
        ],
        hovertemplate="id=%{customdata.nodeId}<extra></extra>",
        marker=dict(
            size=13,
            color=scores,
            colorscale="Blues",
            cmin=min(scores) if scores else 0.0,
            cmax=max(scores) if scores else 1.0,
            line=dict(width=1.0, color="rgba(15,23,42,0.75)"),
            showscale=False,
        ),
        meta={"kind": "graph-nodes"},
    )
    figure = go.Figure(data=[
        edge_trace(global_layout.get("structural_links", []), "structural edge", "rgba(66, 135, 245, 0.55)", 1.8),
        edge_trace(global_layout.get("transition_links", []), "transition edge", "rgba(245, 128, 66, 0.75)", 2.8),
        node_trace,
    ])
    figure.update_layout(
        title=title,
        showlegend=False,
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        margin=dict(l=10, r=10, t=36, b=10),
        paper_bgcolor="white",
        plot_bgcolor="white",
    )
    return figure


def render_bone_mode_layout_comparison(
    pipeline_root: Path,
    window_id: str,
    output_html: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    """Generate HTML comparing Bone modes for the same manifest window."""
    validation_context = CanonicalTransitionValidationContext.load(pipeline_root)
    canonical_graph = validation_context.canonical_graph
    manifest = load_window_manifest(pipeline_root, canonical_graph)
    window, mode_directories = resolve_window_mode_directories(pipeline_root, manifest, window_id)
    graph_projections_by_mode = {
        mode: validation_context.load_graph_layouts(directory, window["timestamps"])
        for mode, directory in mode_directories.items()
    }
    return render_validated_window_bone_mode_layout_comparison(
        canonical_graph=canonical_graph,
        window=window,
        mode_directories=mode_directories,
        graph_projections_by_mode=graph_projections_by_mode,
        source_path=pipeline_root,
        output_html=output_html,
        plotly_js=plotly_js,
    )


def render_validated_window_bone_mode_layout_comparison(
    canonical_graph: dict[str, Any],
    window: dict[str, Any],
    mode_directories: dict[str, Path],
    graph_projections_by_mode: dict[str, dict[int, dict[str, Any]]],
    source_path: Path,
    output_html: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    """Generate mode comparison HTML from the validated canonical graph and projections for the same window."""
    modes = list(mode_directories)
    if modes != list(graph_projections_by_mode):
        raise ValueError("mode directoryとprojectionのmode順が一致しません")
    if len(modes) < 2:
        raise ValueError(f"比較には2種類以上のbone modeが必要です: {window['windowId']}")
    timestamps = list(window["timestamps"])
    expected_timestamp_set = set(timestamps)
    for mode, graph_projections in graph_projections_by_mode.items():
        if set(graph_projections) != expected_timestamp_set:
            raise ValueError(
                f"window {window['windowId']} mode {mode} のtimestamp集合がmanifestと一致しません"
            )
    identity_colors = build_transition_view_model(canonical_graph).identity_colors
    figure_payloads: dict[str, dict[str, dict[str, Any]]] = {}
    global_figure_payloads: dict[str, dict[str, dict[str, Any]]] = {}
    graph_payloads: dict[str, dict[str, dict[str, Any]]] = {}
    global_layouts: dict[str, dict[str, dict[str, Any]]] = {}
    for mode, graph_projections in graph_projections_by_mode.items():
        figure_payloads[mode] = {}
        global_figure_payloads[mode] = {}
        global_layouts[mode] = {}
        graph_payloads[mode] = {}
        for global_layout_name, file_name in (
            ("before", "graph-global-before.json"),
            ("after", "graph-global-after.json"),
        ):
            with (mode_directories[mode] / file_name).open("r", encoding="utf-8") as file:
                global_layout = json.load(file)
            global_layouts[mode][global_layout_name] = global_layout
            global_figure = build_global_layout_figure(global_layout, f"{mode} {global_layout_name}")
            global_figure_payloads[mode][global_layout_name] = global_figure.to_plotly_json()
        for timestamp in timestamps:
            graph_data = graph_projections[timestamp]
            figure = build_graph_view(graph_data, identity_colors)
            figure.update_layout(
                margin=dict(l=10, r=10, t=10, b=10),
                paper_bgcolor="white",
                plot_bgcolor="white",
            )
            figure_payloads[mode][str(timestamp)] = figure.to_plotly_json()
            graph_payloads[mode][str(timestamp)] = graph_data
    summaries = _build_pair_summaries(graph_payloads, timestamps)
    metrics = {
        "byMode": {
            mode: calculate_mode_timestamp_metrics(
                canonical_graph,
                selected_bone_dynamic_ids(global_layouts[mode]["after"]),
                timestamps,
                set(window["containedEventGroupIds"]),
            )
            for mode in modes
        },
        "byPair": build_pair_metric_series(summaries, modes, timestamps),
    }
    comparison_data = {
        "sourcePath": str(source_path.resolve()),
        "windowId": window["windowId"],
        "modes": modes,
        "timestamps": timestamps,
        "figures": figure_payloads,
        "globalFigures": global_figure_payloads,
        "metrics": metrics,
    }
    html = _build_html(comparison_data, plotly_js)
    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(html, encoding="utf-8")
    return output_html


def _build_pair_summaries(
    graph_payloads: dict[str, dict[str, dict[str, Any]]],
    timestamps: list[int],
) -> dict[str, dict[str, dict[str, dict[str, Any]]]]:
    summaries: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for baseline_mode, baseline_by_timestamp in graph_payloads.items():
        summaries[baseline_mode] = {}
        for compare_mode, compare_by_timestamp in graph_payloads.items():
            if baseline_mode == compare_mode:
                continue
            summaries[baseline_mode][compare_mode] = {}
            for timestamp in timestamps:
                summaries[baseline_mode][compare_mode][str(timestamp)] = calculate_timestamp_difference(
                    baseline_by_timestamp[str(timestamp)],
                    compare_by_timestamp[str(timestamp)],
                )
    return summaries


def _build_html(comparison_data: dict[str, Any], plotly_js: str) -> str:
    data_json = _json_for_script_element(comparison_data)
    bootstrap_plotly = go.Figure().to_html(
        full_html=False,
        include_plotlyjs=plotly_include_value(plotly_js),
        config={"displayModeBar": False, "responsive": True},
        div_id="plotly-bootstrap",
    )
    source_path = escape(comparison_data["sourcePath"])
    modes = " / ".join(escape(mode) for mode in comparison_data["modes"])
    script = build_bone_mode_comparison_script()
    return f'''<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bone Mode Layout Comparison</title><style>
* {{ box-sizing: border-box; }}
body {{ margin:0; color:#0f172a; background:#eef3f7; font-family:"Helvetica Neue",Arial,sans-serif; }}
.page {{ max-width:1600px; margin:auto; padding:24px; }}
.page-title {{ margin:0; font-size:28px; }} .page-subtitle {{ color:#64748b; font-size:13px; }}
.panel {{ min-width:0; background:white; border:1px solid rgba(15,23,42,.12); border-radius:20px; overflow:hidden; margin-top:18px; }}
.panel-header {{ display:flex; justify-content:space-between; align-items:baseline; padding:18px 22px 0; }} .panel-title {{ margin:0; font-size:18px; }}
.metric-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(360px, 1fr)); gap:16px; padding:16px 22px 22px; }}
.metric-chart {{ min-height:320px; border:1px solid rgba(15,23,42,.1); border-radius:16px; overflow:hidden; }}
.view-section-title {{ display:inline-block; margin:22px 22px 0; padding:2px 8px; border-radius:8px; background:#dbeafe; font-size:16px; line-height:1.45; }}
.global-row-title {{ margin:0; padding:18px 22px 0; font-size:14px; color:#334155; }}
.timestamp-section {{ margin-top:22px; }}
.timestamp-title {{ margin:0; padding:18px 22px 0; font-size:14px; color:#334155; }}
.graph-grid {{ display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:18px; padding:16px 22px 22px; }}
.graph-card {{ border:1px solid rgba(15,23,42,.1); border-radius:16px; min-width:0; overflow:hidden; }}
.graph-card h3 {{ margin:0; padding:12px 14px 0; font-size:15px; }}
.graph-view {{ width:100%; height:360px; }}
@media (max-width: 1100px) {{ .graph-grid {{ grid-template-columns:1fr; }} }}
#plotly-bootstrap {{ display:none; }}
</style></head><body><main class="page" id="bone-mode-layout-comparison">
<header><h1 class="page-title">Bone Mode Layout Comparison</h1><p class="page-subtitle">Source: {source_path}<br>Modes: {modes}</p></header>
<section class="panel"><div class="panel-header"><h2 class="panel-title">Graph Summary</h2></div><div class="metric-grid" id="metric-grid"><div class="metric-chart" id="event-participant-coverage-chart"></div><div class="metric-chart" id="bone-community-coverage-chart"></div><div class="metric-chart" id="normalized-displacement-chart"></div></div></section>
<section class="panel"><div class="panel-header"><h2 class="panel-title">Graph Views</h2></div><div id="global-graphs"></div><div id="timestamp-graphs"></div></section>
<script type="application/json" id="comparison-data">{data_json}</script>
{bootstrap_plotly}
<script>{script}</script>
</main></body></html>'''


def build_bone_mode_comparison_script() -> str:
    return r'''
(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("comparison-data").textContent);
  const globalGraphs = document.getElementById("global-graphs");
  const timestampGraphs = document.getElementById("timestamp-graphs");
  let selectedNodeId = null;
  const graphElements = [];

  const nodePayloads = (graphElement) => {
    const trace = (graphElement.data || []).find((item) => item.meta && item.meta.kind === "graph-nodes");
    return trace && Array.isArray(trace.customdata) ? trace.customdata : [];
  };
  const opacityFor = (graphElement, nodeId) => nodePayloads(graphElement).map((payload) => (
    nodeId === null || payload.nodeId === nodeId ? 1.0 : 0.12
  ));
  const applyNodeSelection = (nodeId) => {
    selectedNodeId = nodeId;
    graphElements.forEach((graphElement) => {
      const nodeTraceIndex = (graphElement.data || []).findIndex((trace) => trace.meta && trace.meta.kind === "graph-nodes");
      if (nodeTraceIndex >= 0) {
        Plotly.restyle(graphElement, {"marker.opacity": [opacityFor(graphElement, nodeId)]}, [nodeTraceIndex]);
      }
    });
  };
  const handlePlotlyClick = (eventData) => {
    const point = eventData && Array.isArray(eventData.points) ? eventData.points[0] : null;
    const payload = point && point.customdata;
    if (payload && payload.kind === "graph-nodes") applyNodeSelection(payload.nodeId);
  };
  const seriesX = (series) => series.map((point) => point.timestamp);
  const seriesY = (series) => series.map((point) => point.value);
  const metricLayout = (title, yTitle, yRange) => ({
    title: {text: title, font: {size: 14}},
    margin: {l: 48, r: 18, t: 44, b: 44},
    paper_bgcolor: "white",
    plot_bgcolor: "white",
    xaxis: {title: "timestamp", type: "category"},
    yaxis: {title: yTitle, range: yRange},
    legend: {orientation: "h", y: -0.28},
  });
  const renderModeCoverageChart = (elementId, metricName, title) => {
    const traces = data.modes.map((mode) => {
      const series = data.metrics.byMode[mode][metricName];
      return {
        type: "scatter",
        mode: "lines+markers",
        name: mode,
        x: seriesX(series),
        y: seriesY(series),
        customdata: series.map((point) => [point.coveredCount, point.totalCount]),
        hovertemplate: "timestamp=%{x}<br>coverage=%{y:.3f}<br>covered=%{customdata[0]} / %{customdata[1]}<extra>%{fullData.name}</extra>",
      };
    });
    Plotly.react(document.getElementById(elementId), traces, metricLayout(title, "coverage", [0, 1]), {displayModeBar: false, responsive: true});
  };
  const renderDisplacementChart = () => {
    const traces = [];
    Object.entries(data.metrics.byPair).forEach(([pairLabel, metrics]) => {
      [
        ["mean", metrics.meanNormalizedDisplacement],
        ["max", metrics.maxNormalizedDisplacement],
      ].forEach(([metricLabel, series]) => {
        traces.push({
          type: "scatter",
          mode: "lines+markers",
          name: `${pairLabel} ${metricLabel}`,
          x: seriesX(series),
          y: seriesY(series),
          hovertemplate: "timestamp=%{x}<br>displacement=%{y:.4f}<extra>%{fullData.name}</extra>",
        });
      });
    });
    Plotly.react(
      document.getElementById("normalized-displacement-chart"),
      traces,
      metricLayout("Mean / Max Normalized Displacement", "normalized displacement", [0, Math.SQRT2]),
      {displayModeBar: false, responsive: true},
    );
  };
  const renderMetricCharts = () => {
    renderModeCoverageChart("event-participant-coverage-chart", "eventParticipantCoverage", "Event Participant Coverage");
    renderModeCoverageChart("bone-community-coverage-chart", "boneCommunityCoverage", "Bone Community Coverage");
    renderDisplacementChart();
  };
  const createTimestampGraphGrid = (timestamp) => {
    const section = document.createElement("section");
    section.className = "timestamp-section";
    const title = document.createElement("h3");
    title.className = "timestamp-title";
    title.textContent = `timestamp=${timestamp}`;
    const grid = document.createElement("div");
    grid.className = "graph-grid";
    data.modes.forEach((mode) => {
      const card = document.createElement("section");
      card.className = "graph-card";
      const cardTitle = document.createElement("h3");
      cardTitle.textContent = mode;
      const graph = document.createElement("div");
      graph.className = "graph-view";
      graph.dataset.timestamp = String(timestamp);
      graph.dataset.mode = mode;
      card.appendChild(cardTitle);
      card.appendChild(graph);
      grid.appendChild(card);
      graphElements.push(graph);
    });
    section.appendChild(title);
    section.appendChild(grid);
    timestampGraphs.appendChild(section);
  };
  const createSectionTitle = (text) => {
    const title = document.createElement("h3");
    title.className = "view-section-title";
    title.textContent = text;
    return title;
  };
  const createGlobalLayoutGraphGrid = (layoutPhase) => {
    const section = document.createElement("section");
    section.className = "timestamp-section";
    const title = document.createElement("h4");
    title.className = "global-row-title";
    title.textContent = `global-layout-${layoutPhase}`;
    const grid = document.createElement("div");
    grid.className = "graph-grid";
    data.modes.forEach((mode) => {
      const card = document.createElement("section");
      card.className = "graph-card";
      const cardTitle = document.createElement("h3");
      cardTitle.textContent = mode;
      const graph = document.createElement("div");
      graph.className = "graph-view";
      graph.dataset.globalLayoutPhase = layoutPhase;
      graph.dataset.mode = mode;
      card.appendChild(cardTitle);
      card.appendChild(graph);
      grid.appendChild(card);
      graphElements.push(graph);
    });
    section.appendChild(title);
    section.appendChild(grid);
    globalGraphs.appendChild(section);
  };
  const render = () => {
    graphElements.forEach((graphElement) => {
      const mode = graphElement.dataset.mode;
      const globalLayoutPhase = graphElement.dataset.globalLayoutPhase;
      const figure = globalLayoutPhase ? data.globalFigures[mode][globalLayoutPhase] : data.figures[mode][graphElement.dataset.timestamp];
      Plotly.react(graphElement, figure.data, figure.layout, {displayModeBar: false, responsive: true});
      graphElement.on("plotly_click", handlePlotlyClick);
      graphElement.on("plotly_doubleclick", () => applyNodeSelection(null));
    });
    applyNodeSelection(selectedNodeId);
  };
  renderMetricCharts();
  globalGraphs.appendChild(createSectionTitle("骨格"));
  ["before", "after"].forEach((layoutPhase) => createGlobalLayoutGraphGrid(layoutPhase));
  timestampGraphs.appendChild(createSectionTitle("timestampごとの表示"));
  data.timestamps.forEach((timestamp) => createTimestampGraphGrid(timestamp));
  render();
})();
'''.strip()


def _json_for_script_element(value: Any) -> str:
    """Return embeddable JSON with closing script tags escaped."""
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="同一window内の複数bone mode差分比較HTMLを生成します。")
    parser.add_argument("pipeline_root", type=Path, help="canonical graphとwindow manifestを含むdirectory")
    parser.add_argument("window_id", help="比較するmanifest上のwindow ID")
    parser.add_argument("--output-html", type=Path, required=True, help="出力HTMLファイルパス")
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT,
                        help="inline（既定・offline可）またはcdn")
    args = parser.parse_args()
    output = render_bone_mode_layout_comparison(
        args.pipeline_root,
        args.window_id,
        args.output_html,
        args.plotly_js,
    )
    print(f"[ok] bone mode layout comparison -> {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
