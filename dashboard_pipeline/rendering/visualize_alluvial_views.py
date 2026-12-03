import argparse
from pathlib import Path

import plotly.graph_objects as go

from dashboard_pipeline.pipeline.canonical_transition_io import load_transition_graph
from dashboard_pipeline.graph.interaction_payload import build_interaction_payload
from plotly_html import PLOTLY_JS_CHOICES, PLOTLY_JS_DEFAULT, plotly_include_value
from dashboard_pipeline.graph.transition_view_model import build_transition_view_model

MIN_FIG_WIDTH = 900
TIMESTAMP_SPACING = 360


def build_sankey_figure(transition_graph: dict) -> go.Figure:
    """Convert the shared typed view model to a Sankey trace."""
    model = build_transition_view_model(transition_graph)
    keys = sorted(model.communities)
    index_by_key = {key: index for index, key in enumerate(keys)}
    transitions = [transition for transition in model.transitions if transition.flow_count > 0]
    policy_event_by_key = {key: "none" for key in keys}
    for event in model.events:
        if event.event_type == "birth":
            for key in keys:
                if key.timestamp == event.target_timestamp and key.community_id in event.target_community_ids:
                    policy_event_by_key[key] = "birth"
        elif event.event_type == "death":
            for key in keys:
                if key.timestamp == event.source_timestamp and key.community_id in event.source_community_ids:
                    policy_event_by_key[key] = "death"
    link_customdata = [
        build_interaction_payload(
            "alluvial-sankey",
            transitionId=transition.transition_id,
            eventGroupIds=list(transition.event_group_ids),
            sourceTimestamp=transition.source.timestamp,
            targetTimestamp=transition.target.timestamp,
            sourceDynamicCommunityId=transition.source_dynamic_community_id,
            targetDynamicCommunityId=transition.target_dynamic_community_id,
        )
        for transition in transitions
    ]
    figure = go.Figure(data=[go.Sankey(
        arrangement="snap", meta={"kind": "alluvial-sankey"},
        node=dict(
            pad=12, thickness=16, label=[""] * len(keys),
            color=[model.identity_colors[model.communities[key].dynamic_community_id] for key in keys],
            line=dict(color="rgba(40,40,40,0.5)", width=.5),
            customdata=[build_interaction_payload(
                "alluvial-sankey",
                communityId=key.community_id,
                timestamp=key.timestamp,
                dynamicCommunityId=model.communities[key].dynamic_community_id,
                policyEvent=policy_event_by_key[key],
            ) for key in keys],
            hovertemplate=(
                "t=%{customdata.timestamp}<br>community=%{customdata.communityId}"
                "<br>policy event=%{customdata.policyEvent}"
                "<br>birth/death: no accepted incoming/outgoing edge after transition policy"
                "<extra></extra>"
            ),
        ),
        link=dict(
            source=[index_by_key[transition.source] for transition in transitions],
            target=[index_by_key[transition.target] for transition in transitions],
            value=[transition.flow_count for transition in transitions],
            color=["rgba(120,120,120,0.35)"] * len(transitions), customdata=link_customdata,
            hovertemplate="transition=%{customdata.transitionId}<br>events=%{customdata.eventGroupIds}<extra></extra>",
        ),
    )])
    width = max(MIN_FIG_WIDTH, 160 + TIMESTAMP_SPACING * max(1, len(model.timestamps) - 1))
    annotations = [
        dict(x=(index / max(1, len(model.timestamps) - 1)), y=1.08, xref="paper", yref="paper",
             text=f"t={timestamp}", showarrow=False)
        for index, timestamp in enumerate(model.timestamps)
    ]
    annotations.append(dict(
        x=0, y=-0.08, xref="paper", yref="paper", xanchor="left", showarrow=False,
        text=("birth/death = policy適用後にaccepted incoming/outgoing edgeがない状態"
              "（物理的な出現・消滅ではない）"),
    ))
    figure.update_layout(width=width, title="Alluvial View (Sankey)", margin=dict(l=30, r=30, t=70, b=20), annotations=annotations)
    return figure


def convert_to_html(
    transition_graph: dict,
    html_path: Path,
    plotly_js: str = PLOTLY_JS_DEFAULT,
) -> Path:
    figure = build_sankey_figure(transition_graph)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    figure.write_html(str(html_path), include_plotlyjs=plotly_include_value(plotly_js))
    return html_path


def main() -> int:
    parser = argparse.ArgumentParser(description="canonical community-transition-graph.jsonからSankey Alluvial HTMLを生成します。")
    parser.add_argument("data_dir", type=Path, help="community-transition-graph.jsonを含むディレクトリ")
    parser.add_argument("--out_dir", type=Path, default=None)
    parser.add_argument("--plotly-js", choices=PLOTLY_JS_CHOICES, default=PLOTLY_JS_DEFAULT,
                        help="inline（既定・offline可）またはcdn")
    args = parser.parse_args()
    output = (args.out_dir or args.data_dir) / "alluvial_view.html"
    transition_graph = load_transition_graph(args.data_dir)
    print(f"[ok] alluvial view -> {convert_to_html(transition_graph, output, args.plotly_js)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
