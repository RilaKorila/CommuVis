import argparse
import json
from pathlib import Path

import plotly.graph_objects as go

from dashboard_pipeline.pipeline.legacy_flat_transition_io import load_legacy_flat_transition_bundle as load_transition_bundle
from dashboard_pipeline.graph.interaction_payload import build_interaction_payload
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value
from dashboard_pipeline.graph.transition_view_model import build_transition_view_model


def build_graph_view(data: dict, identity_colors: dict[str, str]) -> go.Figure:
    """
    Render the graph layout JSON for one timestamp.
    Use a consistent community palette across timestamps.
    """
    nodes = data["nodes"]
    links = data["links"]

    positions = {node["id"]: (node["x"], node["y"]) for node in nodes}
    edge_x: list[float | None] = []
    edge_y: list[float | None] = []
    edge_customdata: list[dict] = []
    skipped_edges = 0
    for link in links:
        if link["source"] not in positions or link["target"] not in positions:
            skipped_edges += 1
            continue
        source_x, source_y = positions[link["source"]]
        target_x, target_y = positions[link["target"]]
        edge_x.extend([source_x, target_x, None])
        edge_y.extend([source_y, target_y, None])
        edge_payload = build_interaction_payload(
            "graph-edges", sourceNodeId=str(link["source"]), targetNodeId=str(link["target"])
        )
        # Use an object even at Plotly line breaks so customdata can be traversed safely.
        edge_customdata.extend([edge_payload, edge_payload, edge_payload])
    edge_trace = go.Scatter(
        x=edge_x, y=edge_y, mode="lines", line=dict(width=0.5, color="rgba(153,153,153,0.25)"),
        hoverinfo="skip", customdata=edge_customdata, meta={"kind": "graph-edges"},
    )
    envelope_trace = go.Scatter(
        x=[], y=[], mode="markers", customdata=[], meta={"kind": "graph-community-envelope"},
        hovertemplate="community=%{customdata.communityId}<extra></extra>",
        marker=dict(
            symbol="circle",
            size=[],
            color="rgba(148,163,184,0.10)",
            line=dict(color="rgba(100,116,139,0.45)", width=1),
        ),
    )
    customdata = [
        build_interaction_payload(
            "graph-nodes",
            nodeId=str(node["id"]),
            communityId=str(node["communityId"]),
            dynamicCommunityId=str(node["dynamicCommunityId"]),
            eventGroupIds=[str(value) for value in node["eventGroupIds"]],
        )
        for node in nodes
    ]
    node_trace = go.Scatter(
        x=[node["x"] for node in nodes], y=[node["y"] for node in nodes], mode="markers",
        text=[node["id"] for node in nodes], customdata=customdata, meta={"kind": "graph-nodes"},
        hovertemplate=(
            "id=%{customdata.nodeId}<br>"
            "dynamicCommunityId=%{customdata.dynamicCommunityId}<extra></extra>"
        ),
        marker=dict(size=6, color=[identity_colors[item["dynamicCommunityId"]] for item in customdata], showscale=False),
    )
    figure = go.Figure(data=[edge_trace, node_trace, envelope_trace])
    figure.update_layout(showlegend=False, xaxis=dict(visible=False), yaxis=dict(visible=False))
    if skipped_edges:
        print(f"[warn] Skipped {skipped_edges} edges due to missing endpoint nodes.")
    return figure


def convert_json_to_html(
    json_path: Path,
    html_path: Path,
    identity_colors: dict[str, str],
    plotly_js: str = PLOTLY_JS_DEFAULT,
    graph_data: dict | None = None,
) -> Path:
    if graph_data is None:
        with json_path.open("r", encoding="utf-8") as input_file:
            data = json.load(input_file)
    else:
        data = graph_data
    figure = build_graph_view(data, identity_colors)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(str(html_path), include_plotlyjs=plotly_include_value(plotly_js))
    return html_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="canonical community-transition-graph.jsonとgraph-<timestamp>.jsonからGraph View HTMLを生成します。"
    )
    parser.add_argument("data_dir", type=Path, help="canonical JSONとgraph-<timestamp>.jsonを含むディレクトリ")
    parser.add_argument("--out_dir", type=Path, default=None)
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT,
                        help="inline（既定・offline可）またはcdn")
    args = parser.parse_args()
    transition_graph, graph_projections = load_transition_bundle(args.data_dir)
    identity_colors = build_transition_view_model(transition_graph).identity_colors
    graph_files = [(args.data_dir / f"graph-{timestamp}.json", graph_projections[timestamp]) for timestamp in transition_graph["timestamps"]]
    for json_path, graph_data in graph_files:
        relative = json_path.relative_to(args.data_dir)
        html_path = ((args.out_dir / relative) if args.out_dir else json_path).with_suffix(".html")
        convert_json_to_html(json_path, html_path, identity_colors, args.plotly_js, graph_data)
        print(f"[ok] {json_path} -> {html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
