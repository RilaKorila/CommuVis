"""Convert layout optimization metrics CSV to HTML line charts."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value


METRICS = (
    ("stress", "Stress"),
    ("crossing_loss", "Crossing loss"),
    ("overlap_penalty", "Overlap penalty"),
    ("angular_loss", "Angular loss"),
    ("edge_length_deviation", "Edge length deviation"),
    ("transition_displacement", "Transition displacement"),
    ("total_loss", "Total loss"),
)
REQUIRED_COLUMNS = ("window_id", "iteration") + tuple(metric for metric, _ in METRICS)


def render_layout_optimization_metrics(
    input_csv: Path,
    output_html: Path,
    title: str,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    """Save a line chart for each CSV metric so it can be compared across windows."""

    rows = _read_rows(input_csv)
    window_ids = tuple(dict.fromkeys(row["window_id"] for row in rows))
    window_colors = {
        window_id: f"hsl({(index * 137.508) % 360:.3f}, 65%, 42%)"
        for index, window_id in enumerate(window_ids)
    }
    figure = make_subplots(
        rows=len(METRICS),
        cols=1,
        shared_xaxes=True,
        subplot_titles=[label for _, label in METRICS],
        vertical_spacing=0.035,
    )
    for row_index, (metric, label) in enumerate(METRICS, start=1):
        for window_id in window_ids:
            window_rows = [row for row in rows if row["window_id"] == window_id]
            figure.add_trace(
                go.Scatter(
                    x=[int(row["iteration"]) for row in window_rows],
                    y=[float(row[metric]) for row in window_rows],
                    mode="lines",
                    name=window_id,
                    legendgroup=window_id,
                    showlegend=row_index == 1,
                    line={"color": window_colors[window_id]},
                ),
                row=row_index,
                col=1,
            )
        figure.update_yaxes(title_text=label, row=row_index, col=1)

    figure.update_xaxes(title_text="Iteration", row=len(METRICS), col=1)
    figure.update_layout(
        title=title,
        height=300 * len(METRICS),
        hovermode="x unified",
        legend_title_text="Window ID",
        margin={"l": 80, "r": 30, "t": 80, "b": 60},
    )
    output_html.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(
        output_html,
        include_plotlyjs=plotly_include_value(plotly_js),
        config={"responsive": True},
    )
    return output_html


def _read_rows(input_csv: Path) -> list[dict[str, str]]:
    """Validate required columns and load all CSV rows."""

    with input_csv.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or tuple(reader.fieldnames) != REQUIRED_COLUMNS:
            raise ValueError(f"unexpected layout optimization metrics header: {input_csv}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"layout optimization metrics CSV is empty: {input_csv}")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render layout optimization metrics CSV as metric-specific line charts."
    )
    parser.add_argument("input_csv", type=Path)
    parser.add_argument("output_html", type=Path)
    parser.add_argument("--title", required=True)
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT)
    args = parser.parse_args()
    render_layout_optimization_metrics(args.input_csv, args.output_html, args.title, args.plotly_js)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
