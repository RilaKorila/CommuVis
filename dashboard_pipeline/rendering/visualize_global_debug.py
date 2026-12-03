import argparse
import json
from pathlib import Path

import plotly.graph_objects as go


STRUCTURAL_EDGE_COLOR = "rgba(66, 135, 245, 0.65)"
TRANSITION_EDGE_COLOR = "rgba(245, 128, 66, 0.85)"
NODE_COLORSCALE = [
    [0.0, "#dbeafe"],
    [0.35, "#93c5fd"],
    [0.7, "#3b82f6"],
    [1.0, "#1d4ed8"],
]
NODE_SIZE = 18
STRUCTURAL_EDGE_WIDTH = 2.5
TRANSITION_EDGE_WIDTH = 4.0


def build_edge_trace(nodes_by_id: dict, links: list[dict], *, color: str, width: float, name: str) -> go.Scatter:
    edge_x, edge_y = [], []
    for edge in links:
        source = edge["source"]
        target = edge["target"]
        if source not in nodes_by_id or target not in nodes_by_id:
            continue
        x0, y0 = nodes_by_id[source]
        x1, y1 = nodes_by_id[target]
        edge_x += [x0, x1, None]
        edge_y += [y0, y1, None]

    return go.Scatter(
        x=edge_x,
        y=edge_y,
        mode="lines",
        name=name,
        hoverinfo="skip",
        line=dict(width=width, color=color),
    )


def build_figure(data: dict, *, title: str) -> go.Figure:
    nodes = data["nodes"]
    structural_links = data.get("structural_links", [])
    transition_links = data.get("transition_links", [])
    if transition_links:
        print(f"[debug:{title}] transition_links={len(transition_links)}")
    else:
        print(f"[debug:{title}] transition_links=0")
    pos = {node["id"]: (node["x"], node["y"]) for node in nodes}

    structural_trace = build_edge_trace(
        pos,
        structural_links,
        color=STRUCTURAL_EDGE_COLOR,
        width=STRUCTURAL_EDGE_WIDTH,
        name="structural edge",
    )
    transition_trace = build_edge_trace(
        pos,
        transition_links,
        color=TRANSITION_EDGE_COLOR,
        width=TRANSITION_EDGE_WIDTH,
        name="transition edge",
    )

    scores = [float(node.get("score", 0.0)) for node in nodes]
    node_trace = go.Scatter(
        x=[node["x"] for node in nodes],
        y=[node["y"] for node in nodes],
        mode="markers",
        name="meta node",
        text=[node["id"] for node in nodes],
        hovertemplate="id=%{text}<extra></extra>",
        marker=dict(
            size=NODE_SIZE,
            color=scores,
            colorscale=NODE_COLORSCALE,
            cmin=min(scores) if scores else 0.0,
            cmax=max(scores) if scores else 1.0,
            line=dict(width=1.0, color="rgba(20,20,20,0.75)"),
            showscale=True,
            colorbar=dict(title="score"),
        ),
    )

    fig = go.Figure(data=[structural_trace, transition_trace, node_trace])
    fig.update_layout(
        title=title,
        showlegend=True,
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    return fig


def convert_json_to_html(json_path: Path, html_path: Path) -> Path:
    with json_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    fig = build_figure(data, title=json_path.stem)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(html_path), include_plotlyjs="cdn")
    return html_path


def convert_global_debug_layouts(data_dir: Path, out_dir: Path) -> tuple[Path, Path]:
    """Write the before and after global layouts for one window and mode to their own namespace."""
    required_names = ("graph-global-before.json", "graph-global-after.json")
    missing_names = [name for name in required_names if not (data_dir / name).is_file()]
    if missing_names:
        raise ValueError(f"{data_dir}: required global debug artifactがありません: {missing_names}")

    output_paths = tuple(
        convert_json_to_html(data_dir / name, out_dir / Path(name).with_suffix(".html"))
        for name in required_names
    )
    return output_paths


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert graph-global-before/after JSON files into debug HTML visualizations."
    )
    parser.add_argument("data_dir", type=Path, help="Directory containing graph-global-before/after.json")
    parser.add_argument(
        "--out_dir",
        type=Path,
        default=None,
        help="Optional output directory for HTML files. Defaults to data_dir.",
    )
    args = parser.parse_args()

    data_dir = args.data_dir
    if not data_dir.is_dir():
        raise ValueError(f"Directory not found: {data_dir}")

    output_paths = convert_global_debug_layouts(data_dir, args.out_dir or data_dir)
    for html_path in output_paths:
        print(f"[ok] {data_dir / html_path.with_suffix('.json').name} -> {html_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
