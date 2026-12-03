"""Centralize the policy for embedding Plotly JavaScript.

The default, inline, lets users open the generated HTML without network access. For cdn,
the Plotly Python version pinned in requirements.txt supplies the matching URL,
which updates with the Python package.
"""

PLOTLY_JS_DEFAULT = "inline"
PLOTLY_JS_CHOICES = ("inline", "cdn")


def plotly_include_value(mode: str) -> bool | str:
    """Convert the CLI option to a Plotly include_plotlyjs value."""
    if mode == "inline":
        return True
    if mode == "cdn":
        return "cdn"
    raise ValueError(f"未対応のPlotly JavaScript modeです: {mode}")
