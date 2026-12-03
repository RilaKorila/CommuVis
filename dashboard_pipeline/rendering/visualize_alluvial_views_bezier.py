import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import plotly.graph_objects as go

from dashboard_pipeline.pipeline.canonical_transition_io import load_transition_graph
from dashboard_pipeline.graph.interaction_payload import build_interaction_payload
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value
from dashboard_pipeline.graph.transition_view_model import (
    CommunityKey,
    EventViewModel,
    TransitionGraphViewModel,
    TransitionViewModel,
    build_event_aware_order_by_timestamp,
    build_transition_view_model,
)

# 400 px is the midpoint of the 320 to 480 px range and a practical minimum for showing one timestamp in the Dashboard.
MIN_USABLE_FIG_WIDTH = 400
TIMESTAMP_SPACING = 120
FIG_HEIGHT = 800
MARGIN_LEFT = 80
MARGIN_RIGHT = 80
TRANSITION_LINE_WIDTH_SCALE = 1.3
MARGIN_TOP = 80
MARGIN_BOTTOM = 60
BLOCK_WIDTH = 50
@dataclass(frozen=True)
class CommunityBlock:
    key: CommunityKey
    y0: float
    y1: float


def build_event_aware_alluvial_figure(transition_graph: dict) -> go.Figure:
    """Build an event-aware Alluvial figure from the canonical graph alone."""
    return _render_view_model(build_transition_view_model(transition_graph))


def _render_view_model(model: TransitionGraphViewModel) -> go.Figure:
    if not model.timestamps:
        raise ValueError("Alluvial Viewには1個以上のtimestampが必要です")
    interval_count = max(0, len(model.timestamps) - 1)
    content_width = (
        MARGIN_LEFT
        + TIMESTAMP_SPACING * interval_count
        + BLOCK_WIDTH / 2
        + MARGIN_RIGHT
    )
    figure_width = max(MIN_USABLE_FIG_WIDTH, content_width)
    x_by_timestamp: dict[int, float] = {
        timestamp: float(MARGIN_LEFT + index * TIMESTAMP_SPACING)
        for index, timestamp in enumerate(model.timestamps)
    }
    blocks = _build_blocks(model)
    figure = go.Figure()
    for transition in model.transitions:
        _add_transition_trace(figure, transition, model, blocks, x_by_timestamp)
    shapes = [
        _block_shape(block, model, x_by_timestamp)
        for block in blocks.values()
    ]
    for block in blocks.values():
        _add_community_trace(figure, block, model, x_by_timestamp)
    for event in model.events:
        _add_event_trace(figure, event, model, blocks, x_by_timestamp)
    for timestamp in model.timestamps:
        figure.add_trace(go.Scatter(
            x=[x_by_timestamp[timestamp]], y=[MARGIN_TOP - 28],
            mode="markers+text", text=[f"t={timestamp}"], textposition="middle center",
            textfont=dict(size=12, color="#333"),
            marker=dict(size=55, color="rgba(0,0,0,0.001)"),
            customdata=[build_interaction_payload("alluvial-timestamp", timestamp=timestamp)],
            meta={"kind": "alluvial-timestamp"},
            hovertemplate="t=%{customdata.timestamp}<extra></extra>",
            showlegend=False,
        ))
    # Use the same x-axis range as figure_width, which includes MARGIN_LEFT and MARGIN_RIGHT.
    # Set both Plotly margins to zero so TIMESTAMP_SPACING remains a width in actual pixels.
    figure.update_layout(
        width=figure_width, height=FIG_HEIGHT, margin=dict(l=0, r=0, t=20, b=10),
        xaxis=dict(visible=False, range=[0, figure_width]),
        yaxis=dict(visible=False, autorange="reversed", range=[FIG_HEIGHT, 0]),
        plot_bgcolor="white", paper_bgcolor="white", shapes=shapes,
        showlegend=False,
    )
    return figure


def _build_blocks(model: TransitionGraphViewModel) -> dict[CommunityKey, CommunityBlock]:
    blocks: dict[CommunityKey, CommunityBlock] = {}
    order_by_timestamp = build_event_aware_order_by_timestamp(model)
    for timestamp, community_keys in order_by_timestamp.items():
        communities = [model.communities[key] for key in community_keys]
        total_size = sum(community.size for community in communities) or max(1, len(communities))
        cursor = 0.0
        for community in communities:
            height = community.size / total_size
            blocks[community.key] = CommunityBlock(community.key, cursor, cursor + height)
            cursor += height
    return blocks


def _scale_y(value: float) -> float:
    return MARGIN_TOP + (FIG_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM) * value


def _bezier_points(x1: float, y1: float, x2: float, y2: float, steps: int = 24) -> tuple[list[float], list[float]]:
    control_distance = (x2 - x1) * 0.35
    x_values: list[float] = []
    y_values: list[float] = []
    for index in range(steps + 1):
        ratio = index / steps
        remaining = 1 - ratio
        x_values.append(
            remaining ** 3 * x1
            + 3 * remaining ** 2 * ratio * (x1 + control_distance)
            + 3 * remaining * ratio ** 2 * (x2 - control_distance)
            + ratio ** 3 * x2
        )
        y_values.append(remaining ** 3 * y1 + 3 * remaining ** 2 * ratio * y1 + 3 * remaining * ratio ** 2 * y2 + ratio ** 3 * y2)
    return x_values, y_values


def _add_transition_trace(
    figure: go.Figure,
    transition: TransitionViewModel,
    model: TransitionGraphViewModel,
    blocks: dict[CommunityKey, CommunityBlock],
    x_by_timestamp: dict[int, float],
) -> None:
    source_block = blocks[transition.source]
    target_block = blocks[transition.target]
    x_values, y_values = _bezier_points(
        x_by_timestamp[transition.source.timestamp] + BLOCK_WIDTH / 2,
        _scale_y((source_block.y0 + source_block.y1) / 2),
        x_by_timestamp[transition.target.timestamp] - BLOCK_WIDTH / 2,
        _scale_y((target_block.y0 + target_block.y1) / 2),
    )
    metadata = build_interaction_payload(
        "alluvial-transition",
        transitionId=transition.transition_id,
        eventGroupIds=list(transition.event_group_ids),
        sourceTimestamp=transition.source.timestamp,
        targetTimestamp=transition.target.timestamp,
        sourceCommunityId=transition.source.community_id,
        targetCommunityId=transition.target.community_id,
        sourceDynamicCommunityId=transition.source_dynamic_community_id,
        targetDynamicCommunityId=transition.target_dynamic_community_id,
        hasEvent=bool(transition.event_group_ids),
        sourceColor=model.identity_colors[transition.source_dynamic_community_id],
        flowCount=transition.flow_count,
    )
    figure.add_trace(go.Scatter(
        x=x_values, y=y_values, mode="lines",
        line=dict(color="rgba(169,169,169,0.95)", width=max(1.0, math.sqrt(transition.flow_count) * TRANSITION_LINE_WIDTH_SCALE),
                  dash="dash" if {"split", "merge"}.intersection(transition.event_types) else "solid"),
        customdata=[metadata] * len(x_values), meta={"kind": "alluvial-transition"},
        hovertemplate="transition=%{customdata.transitionId}<br>flow=%{customdata.flowCount}<extra></extra>",
        showlegend=False,
    ))


def _block_shape(
    block: CommunityBlock,
    model: TransitionGraphViewModel,
    x_by_timestamp: dict[int, float],
) -> dict:
    community = model.communities[block.key]
    x = x_by_timestamp[block.key.timestamp]
    block_key = {
        "timestamp": block.key.timestamp,
        "communityId": block.key.community_id,
        "dynamicCommunityId": community.dynamic_community_id,
    }
    return dict(
        type="rect",
        name="community-block:" + json.dumps(
            block_key,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ),
        x0=x - BLOCK_WIDTH / 2,
        x1=x + BLOCK_WIDTH / 2,
        y0=_scale_y(block.y0), y1=_scale_y(block.y1),
        line=dict(color="rgba(30,30,30,0.6)", width=1),
        fillcolor=model.identity_colors[community.dynamic_community_id],
    )


def _add_community_trace(
    figure: go.Figure,
    block: CommunityBlock,
    model: TransitionGraphViewModel,
    x_by_timestamp: dict[int, float],
) -> None:
    """Keep the shapes for display and overlay a clickable trace carrying the interaction data."""
    community = model.communities[block.key]
    linked_target_keys = sorted({
        transition.target
        for transition in model.transitions
        if transition.source == block.key
    })
    linked_source_keys = sorted({
        transition.source
        for transition in model.transitions
        if transition.target == block.key
    })
    incident_transition_ids = sorted(
        transition.transition_id
        for transition in model.transitions
        if transition.source == block.key or transition.target == block.key
    )
    metadata = build_interaction_payload(
        "alluvial-community",
        timestamp=block.key.timestamp,
        communityId=block.key.community_id,
        dynamicCommunityId=community.dynamic_community_id,
        linkedSourceTimestamp=linked_source_keys[0].timestamp if linked_source_keys else block.key.timestamp,
        linkedSourceCommunityIds=[key.community_id for key in linked_source_keys],
        linkedSourceDynamicCommunityIds=[
            model.communities[key].dynamic_community_id for key in linked_source_keys
        ],
        linkedTargetTimestamp=linked_target_keys[0].timestamp if linked_target_keys else block.key.timestamp,
        linkedTargetCommunityIds=[key.community_id for key in linked_target_keys],
        linkedTargetDynamicCommunityIds=[
            model.communities[key].dynamic_community_id for key in linked_target_keys
        ],
        transitionIds=incident_transition_ids,
    )
    figure.add_trace(go.Scatter(
        x=[x_by_timestamp[block.key.timestamp]],
        y=[_scale_y((block.y0 + block.y1) / 2)],
        mode="markers",
        marker=dict(symbol="square", size=BLOCK_WIDTH, color="rgba(0,0,0,0.001)"),
        customdata=[metadata], meta={"kind": "alluvial-community"},
        hovertemplate=("t=%{customdata.timestamp}<br>community=%{customdata.communityId}"
                       "<br>dynamic=%{customdata.dynamicCommunityId}<extra></extra>"),
        showlegend=False,
    ))


def _add_event_trace(
    figure: go.Figure,
    event: EventViewModel,
    model: TransitionGraphViewModel,
    blocks: dict[CommunityKey, CommunityBlock],
    x_by_timestamp: dict[int, float],
) -> None:
    if event.event_type in {"split", "death"}:
        anchor = CommunityKey(event.source_timestamp, event.source_community_ids[0])
        offset = BLOCK_WIDTH / 2 + 10
    else:
        anchor = CommunityKey(event.target_timestamp, event.target_community_ids[0])
        offset = -(BLOCK_WIDTH / 2 + 10)
    block = blocks[anchor]
    symbols = {"split": "triangle-right", "merge": "triangle-left", "birth": "circle-open", "death": "x", "complex": "diamond"}
    dynamic_community_ids = sorted({
        model.communities[key].dynamic_community_id
        for key in model.communities
        if (
            key.timestamp == event.source_timestamp and key.community_id in event.source_community_ids
        ) or (
            key.timestamp == event.target_timestamp and key.community_id in event.target_community_ids
        )
    })
    metadata = build_interaction_payload(
        "alluvial-event",
        eventGroupId=event.event_group_id,
        eventType=event.event_type,
        sourceTimestamp=event.source_timestamp,
        targetTimestamp=event.target_timestamp,
        transitionIds=list(event.transition_ids),
        sourceCommunityIds=list(event.source_community_ids),
        targetCommunityIds=list(event.target_community_ids),
        dynamicCommunityIds=dynamic_community_ids,
        flowCount=event.flow_count,
    )
    figure.add_trace(go.Scatter(
        x=[x_by_timestamp[anchor.timestamp] + offset], y=[_scale_y((block.y0 + block.y1) / 2)], mode="markers",
        marker=dict(symbol=symbols[event.event_type], size=13, color="#222222", line=dict(color="white", width=1)),
        customdata=[metadata], meta={"kind": "alluvial-event"},
        hovertemplate="type=%{customdata.eventType}<extra></extra>", showlegend=False,
    ))


def convert_to_html(
    transition_graph: dict,
    out_html: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    figure = build_event_aware_alluvial_figure(transition_graph)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(str(out_html), include_plotlyjs=plotly_include_value(plotly_js))
    return out_html


def main() -> int:
    parser = argparse.ArgumentParser(description="canonical community-transition-graph.jsonからevent-aware Alluvial HTMLを生成します。")
    parser.add_argument("data_dir", type=Path, help="community-transition-graph.jsonを含むディレクトリ")
    parser.add_argument("--out_dir", type=Path, default=None)
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT,
                        help="inline（既定・offline可）またはcdn")
    args = parser.parse_args()
    output = (args.out_dir or args.data_dir) / "alluvial_view_bezier.html"
    transition_graph = load_transition_graph(args.data_dir)
    print(f"[ok] block+bezier alluvial -> {convert_to_html(transition_graph, output, args.plotly_js)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
