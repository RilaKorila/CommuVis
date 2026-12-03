"""Build the Dashboard graph section from a loaded window bundle."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from html import escape
import json

import plotly.graph_objects as go

from dashboard_pipeline.dashboard.dashboard_window_artifact_source import WindowTransitionBundle
from dashboard_pipeline.dashboard.dashboard_window_catalog import BoneModeSerializedName
from dashboard_pipeline.rendering.visualize_dynamicgraphlayout import build_graph_view


@dataclass(frozen=True)
class DashboardWindowGraphCard:
    """Graph View figure generated from the Graph Layout for one timestamp."""

    timestamp: int
    figure: go.Figure


@dataclass(frozen=True)
class DashboardWindowSection:
    """Ordered collection of graph cards for one window and Bone mode."""

    window_id: str
    bone_mode_serialized_name: BoneModeSerializedName
    graph_cards: tuple[DashboardWindowGraphCard, ...]

    @classmethod
    def build(
        cls,
        window_bundle: WindowTransitionBundle,
        identity_colors: dict[str, str],
    ) -> DashboardWindowSection:
        """Generate Graph View figures in the timestamp order of the bundle."""

        graph_cards = tuple(
            _build_dashboard_graph_card(
                timestamp,
                window_bundle.graph_layouts_by_timestamp[timestamp],
                identity_colors,
            )
            for timestamp in window_bundle.timestamps
        )
        return cls(
            window_id=window_bundle.window_id,
            bone_mode_serialized_name=window_bundle.bone_mode_serialized_name,
            graph_cards=graph_cards,
        )

    def render(self) -> str:
        """Return all graph cards in the window as HTML sections with identifying metadata."""

        escaped_window_id = escape(self.window_id, quote=True)
        serialized_name = str(self.bone_mode_serialized_name)
        escaped_serialized_name = escape(serialized_name, quote=True)
        graph_card_html = []
        for card in self.graph_cards:
            figure_html = card.figure.to_html(
                full_html=False,
                include_plotlyjs=False,
                config={"displayModeBar": False, "responsive": True},
                div_id=_graph_view_div_id(self, card.timestamp),
            )
            graph_card_html.append(
                f'<section class="graph-card" data-window-id="{escaped_window_id}" '
                f'data-mode="{escaped_serialized_name}" data-timestamp="{card.timestamp}">'
                f'<div class="graph-card-header">t={card.timestamp}</div>'
                f'<div class="graph-card-body">{figure_html}</div></section>'
            )
        return (
            f'<section class="dashboard-window-section" '
            f'data-window-id="{escaped_window_id}" data-mode="{escaped_serialized_name}">'
            f'{"".join(graph_card_html)}</section>'
        )


def _build_dashboard_graph_card(
    timestamp: int,
    graph_layout: dict,
    identity_colors: dict[str, str],
) -> DashboardWindowGraphCard:
    """Adjust the margins to give the Graph View more room in its Dashboard card."""

    figure = build_graph_view(graph_layout, identity_colors)
    figure.update_layout(margin=dict(l=20, r=20, t=10, b=20))
    return DashboardWindowGraphCard(timestamp=timestamp, figure=figure)


def _graph_view_div_id(section: DashboardWindowSection, timestamp: int) -> str:
    """Derive an HTML-safe Plotly container ID from the identity of the Dashboard section."""

    serialized_identity = json.dumps(
        [section.window_id, str(section.bone_mode_serialized_name), timestamp],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    # Hash the section identity to generate a unique ID.
    identity_digest = sha256(serialized_identity.encode("utf-8")).hexdigest()
    return f"graph-view-{identity_digest}"
