"""Greyscale-first plotting defaults for matplotlib / seaborn.

This module is the single source of the curated palettes, IBM Plex Sans
typography, tight-whitespace rcParams, and dpi values for every matplotlib
figure of the pack: ``SCREEN_DPI`` (150) for on-screen figures and
``EXPORT_DPI`` (300) for saved files. Notebook templates and docs import it
instead of copying values.

Goal:
- Editorial, non-stock publication figures with IBM Plex Sans, crisp readable
  text (no micro-fonts), minimal wasted whitespace, and no in-plot titles
  (titles belong in the figure legend).
- Series default to neutral greys with distinct line styles; one curated
  accent (``VizConfig.accent``) marks the finding, and ``PALETTES`` provides
  curated non-stock palettes when color encodes categories.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib as mpl
from cycler import cycler
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.backend_bases import RendererBase
from matplotlib.figure import Figure
from matplotlib.text import Annotation, Text

if TYPE_CHECKING:
    from matplotlib.typing import RcKeyType

SCREEN_DPI = 150  # figure.dpi: figures shown in a notebook or window
EXPORT_DPI = 300  # savefig.dpi: figures written to PNG, PDF or SVG

FONT_STACK = ["IBM Plex Sans", "Liberation Sans", "DejaVu Sans", "Arial", "sans-serif"]
_BUNDLED_FONTS_REGISTERED = False


def _register_bundled_fonts() -> None:
    """Register bundled IBM Plex Sans TrueType files with matplotlib once per process."""
    global _BUNDLED_FONTS_REGISTERED
    if _BUNDLED_FONTS_REGISTERED:
        return
    fonts_dir = Path(__file__).resolve().parent / "fonts"
    if fonts_dir.is_dir():
        for font_path in sorted(fonts_dir.glob("*.ttf")):
            try:
                font_manager.fontManager.addfont(str(font_path))
            except Exception:
                pass
    _BUNDLED_FONTS_REGISTERED = True


@dataclass(frozen=True)
class VizConfig:
    medium: str = "notebook"      # notebook | paper | slides
    background: str = "light"     # light | dark
    font_scale: float = 1.0
    dpi: int = SCREEN_DPI
    accent: str = "#D34B24"  # the one highlighted finding


TUFTE_COLORS = {
    "light_bg": "#ffffff",
    "dark_bg": "#151515",
    "light_text": "#111111",
    "dark_text": "#dddddd",
    "light_secondary": "#555555",
    "dark_secondary": "#a0a0a0",
    "light_axis": "#cccccc",
    "dark_axis": "#444444",
    "series_default": "#666666",
    "series_default_dark": "#999999",
    # Curated non-stock editorial highlight (burnt rust on light, amber gold on dark).
    "highlight": "#D34B24",
    "highlight_dark": "#FFAF00",
}

# Curated editorial palettes (avoid matplotlib tab10 / seaborn / stock LLM defaults).
# Light sand/parchment/stone entries (#E7D8C3, #F5EBDD, #DEDED2) are best for
# fills, bands, or container backgrounds rather than thin strokes on white.
PALETTES: dict[str, list[str]] = {
    "amber_teal": ["#D34B24", "#3C7F72", "#FFAF00", "#979202", "#CE7E00"],
    "berry_slate": ["#A54F6F", "#3D475F", "#3C8D65", "#BCA24F"],
    "teal_terracotta": ["#2F6F73", "#C46B3E", "#D4A437", "#3B2F2A", "#E7D8C3"],
    "slate_sage": ["#2F4F4F", "#C96B45", "#D8B24A", "#7F8B7A", "#F5EBDD"],
    "crimson_navy": ["#A92717", "#2C395C", "#B9A727", "#A2A0B3", "#DEDED2"],
    "vivid_dark": ["#FF77FF", "#00BFFF", "#FF6F00", "#FFD700"],
    "okabe_ito": [
        "#E69F00",
        "#56B4E9",
        "#009E73",
        "#0072B2",
        "#D55E00",
        "#CC79A7",
        "#F0E442",
        "#000000",
    ],
}

# Neutral series cycle: grey steps plus line styles, so series stay
# distinguishable in greyscale print without relying on color.
GREY_SERIES = ["#333333", "#7a7a7a", "#a8a8a8", "#555555"]
GREY_SERIES_DARK = ["#dddddd", "#999999", "#6e6e6e", "#bbbbbb"]
LINE_STYLES = ["-", "--", ":", "-."]
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]
BAR_HATCHES = ["///", "...", "xxx", "\\\\", "+++", ""]
SPARSE_MARKER_THRESHOLD = 15

# seaborn has no "slides" context; "talk" is its presentation size.
SEABORN_CONTEXTS = {"paper": "paper", "notebook": "notebook", "slides": "talk"}


def _maybe_set_retina() -> None:
    """Make notebook output crisper if running inside IPython."""
    try:
        from IPython import get_ipython  # noqa: PLC0415  # Optional notebook backend.

        ip = get_ipython()
        if ip is not None:
            ip.run_line_magic("config", "InlineBackend.figure_format = 'retina'")
    except Exception:
        pass


def set_beautiful_style(
    *,
    medium: str = "notebook",
    background: str = "light",
    font_scale: float = 1.0,
    dpi: int = SCREEN_DPI,
) -> VizConfig:
    """Set global plotting defaults with IBM Plex Sans and tight layout.

    Parameters
    ----------
    medium:
        notebook | paper | slides
    background:
        light | dark
    font_scale:
        Additional scale factor applied to font sizes.
    dpi:
        Figure DPI for on-screen rendering (``SCREEN_DPI``). Saved files always use
        ``EXPORT_DPI``.
    """
    _register_bundled_fonts()
    _maybe_set_retina()

    # Generous base size ladder (points) to prevent small/micro text.
    base = {
        "paper":    {"title": 11, "label": 10, "tick": 9,  "legend": 9},
        "notebook": {"title": 14, "label": 12, "tick": 11, "legend": 11},
        "slides":   {"title": 19, "label": 15, "tick": 13, "legend": 13},
    }.get(medium, {"title": 14, "label": 12, "tick": 11, "legend": 11})

    title = base["title"] * font_scale
    label = base["label"] * font_scale
    tick = base["tick"] * font_scale
    legend = base["legend"] * font_scale

    is_dark = background.lower() == "dark"

    # Neutral ink colors (avoid pure harsh black/white contrast).
    fg = TUFTE_COLORS["dark_text"] if is_dark else TUFTE_COLORS["light_text"]
    grid = TUFTE_COLORS["dark_axis"] if is_dark else TUFTE_COLORS["light_axis"]
    face = TUFTE_COLORS["dark_bg"] if is_dark else TUFTE_COLORS["light_bg"]
    secondary = TUFTE_COLORS["dark_secondary"] if is_dark else TUFTE_COLORS["light_secondary"]
    greys = GREY_SERIES_DARK if is_dark else GREY_SERIES
    accent = TUFTE_COLORS["highlight_dark"] if is_dark else TUFTE_COLORS["highlight"]

    rc: dict[RcKeyType, object] = {
        # Figure / save / tight whitespace
        "figure.dpi": dpi,
        "savefig.dpi": EXPORT_DPI,
        # A tight crop changes the page size and therefore placed type sizes.
        "savefig.bbox": None if medium == "paper" else "tight",
        "savefig.pad_inches": 0.02,
        "figure.facecolor": face,
        "axes.facecolor": face,
        "axes.xmargin": 0.02,
        "axes.ymargin": 0.04,
        "figure.constrained_layout.w_pad": 0.03,
        "figure.constrained_layout.h_pad": 0.03,
        "figure.constrained_layout.wspace": 0.03,
        "figure.constrained_layout.hspace": 0.03,
        # Typography: IBM Plex Sans first
        "font.family": "sans-serif",
        "font.sans-serif": list(FONT_STACK),
        "text.color": fg,
        "axes.labelcolor": secondary,
        "axes.titlecolor": fg,
        "font.size": label,
        "axes.titlesize": title,
        "axes.labelsize": label,
        "xtick.color": fg,
        "ytick.color": fg,
        "xtick.labelsize": tick,
        "ytick.labelsize": tick,
        # Lines / markers: neutral greys first; color only via accent or PALETTES.
        "axes.prop_cycle": cycler(color=greys) + cycler(linestyle=LINE_STYLES),
        "lines.linewidth": 1.6,
        "lines.markersize": 4,
        # Axes / spines
        "axes.axisbelow": True,
        "axes.edgecolor": grid,
        "axes.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "grid.color": grid,
        "grid.linewidth": 0.5,
        "grid.alpha": 0.12,
        # Editable vector exports and crisp bar hatching
        "pdf.fonttype": 42,
        "svg.fonttype": "none",
        "hatch.linewidth": 0.8,
        # Ticks
        "xtick.direction": "in",
        "ytick.direction": "in",
        "xtick.major.size": 4,
        "ytick.major.size": 4,
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        # Legend
        "legend.frameon": False,
        "legend.fontsize": legend,
        "legend.title_fontsize": legend,
    }

    mpl.rcParams.update(rc)

    # If seaborn is available, use it for coherent themes/palettes.
    try:
        import seaborn as sns  # noqa: PLC0415  # Optional plotting backend.
    except ImportError:
        sns = None
    if sns is not None:
        context = SEABORN_CONTEXTS.get(medium, "notebook")
        sns.set_theme(style="white", context=context)
        sns.set_context(context, font_scale=font_scale)
        mpl.rcParams.update(rc)

    return VizConfig(
        medium=medium,
        background=background,
        font_scale=font_scale,
        dpi=dpi,
        accent=accent,
    )


def despine(ax: Axes) -> Axes:
    """Remove top/right spines and soften left/bottom."""
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_alpha(0.8)
    ax.spines["bottom"].set_alpha(0.8)
    return ax


def apply_range_frame(ax: Axes, x_data: Sequence[float], y_data: Sequence[float]) -> Axes:
    """Constrain visible axis lines to the observed data range."""
    despine(ax)
    x_values = list(x_data)
    y_values = list(y_data)
    if x_values:
        ax.spines["bottom"].set_bounds(min(x_values), max(x_values))
    if y_values:
        ax.spines["left"].set_bounds(min(y_values), max(y_values))
    ax.tick_params(direction="in", length=3, width=0.6)
    return ax


class _EndLabel(Annotation):
    """Lay out a column of end labels again when the renderer or axes change."""

    offset: tuple[float, float]
    original: str

    def fit_name(self, renderer: RendererBase, width: float) -> float:
        """Wrap plain names within a share of the canvas using the active font."""
        if "\n" not in self.original and "$" not in self.original:
            lines: list[str] = []
            line = ""
            for word in self.original.split(" "):
                trial = f"{line} {word}" if line else word
                length, _, _ = renderer.get_text_width_height_descent(
                    trial, self.get_fontproperties(), ismath=False
                )
                if length > width and line:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            self.set_text("\n".join([*lines, line]))
        # Annotation bounds include the leader. Only measure the text here.
        return Text.get_window_extent(self, renderer).height

    def update_positions(self, renderer: RendererBase) -> None:
        """Keep leaders anchored to data in linear, log and inverted axes."""
        ax = self.axes
        if ax is None:
            return
        points = ax.figure.dpi / 72
        labels = [
            item
            for item in ax.texts
            if isinstance(item, _EndLabel) and item.get_visible()
        ]
        anchors = {item: ax.transData.transform(item.xy) for item in labels}
        labels.sort(key=lambda item: (anchors[item][1], item.get_text()))
        heights = {
            item: max(
                item.fit_name(renderer, ax.figure.bbox.width * 0.38),
                float(item.get_fontsize()) * points * 1.25,
            )
            + 2 * points
            for item in labels
        }
        remaining = sum(heights.values())
        if remaining > ax.bbox.height:
            raise ValueError("End labels need a taller panel or an external key.")
        # Reserve room for later labels, even at the top edge.
        floor = ax.bbox.y0
        for item in labels:
            x, y = anchors[item]
            half = heights[item] / 2
            ceiling = ax.bbox.y1 - remaining + half
            center = min(max(y + item.offset[1] * points, floor + half), ceiling)
            if item is self:
                dx = (ax.bbox.x1 - x) / points + self.offset[0]
                dy = (center - y) / points
                self.set_position((dx, dy))
                if self.arrow_patch is not None:
                    self.arrow_patch.set_visible(
                        abs(dy) > 0.5 or dx > self.offset[0] + 6
                    )
                break
            floor = center + half
            remaining -= heights[item]
        super().update_positions(renderer)


def direct_label(
    ax: Axes,
    x_data: Sequence[float],
    y_data: Sequence[float],
    label: str,
    *,
    color: str | None = None,
    offset: tuple[float, float] = (11, 0),
) -> Axes:
    """Label the last observed point, separating close labels in display space."""
    if len(x_data) != len(y_data):
        raise ValueError("A series must have one x coordinate per y value.")
    for x, y in reversed(list(zip(x_data, y_data, strict=True))):
        if x is None or y is None:
            continue
        anchor = float(ax.convert_xunits(x)), float(ax.convert_yunits(y))
        if all(map(math.isfinite, anchor)):
            break
    else:
        return ax
    ink = color or str(mpl.rcParams["text.color"])
    pattern = next(
        (line.get_linestyle() for line in ax.lines if line.get_label() == str(label)),
        "-",
    )
    annotation = _EndLabel(
        label,
        xy=anchor,
        xytext=offset,
        textcoords="offset points",
        color=ink,
        fontsize=mpl.rcParams["axes.labelsize"],
        va="center",
        clip_on=False,
        arrowprops={
            "arrowstyle": "-",
            "color": ink,
            "linewidth": 0.8,
            "linestyle": "-" if pattern == "None" else pattern,
            "relpos": (0, 0.5),
            "shrinkA": 1,
            "shrinkB": 2,
        },
    )
    annotation.original = str(label)
    annotation.offset = offset
    ax.add_artist(annotation)
    return ax


def annotate_point(
    ax: Axes,
    x: float,
    y: float,
    text: str,
    *,
    color: str | None = None,
    offset: tuple[float, float] = (0, 20),
) -> Axes:
    """Annotate one notable point with a restrained leader line."""
    color = color or str(mpl.rcParams["text.color"])
    ax.annotate(
        text,
        xy=(x, y),
        xytext=offset,
        textcoords="offset points",
        color=color,
        fontsize=mpl.rcParams.get("xtick.labelsize", 9),
        fontstyle="italic",
        ha="center",
        arrowprops={"arrowstyle": "-", "color": mpl.rcParams["axes.edgecolor"], "lw": 0.6},
    )
    return ax


def sparkline(
    ax: Axes,
    values: Sequence[float],
    *,
    color: str | None = None,
    accent: str = TUFTE_COLORS["highlight"],
    mark_min_max: bool = True,
    mark_endpoint: bool = True,
) -> Axes:
    """Draw a compact trend with no axes or grid.

    The minimum and maximum are marked in the secondary grey; the last point
    takes the one accent color (pass ``cfg.accent`` for a dark background).
    """
    color = color or str(mpl.rcParams["text.color"])
    data = list(values)
    if not data:
        return ax
    x = list(range(len(data)))
    ax.plot(x, data, color=color, linewidth=1.2)
    if mark_min_max:
        mark_color = str(mpl.rcParams["axes.labelcolor"])
        min_i = min(range(len(data)), key=data.__getitem__)
        max_i = max(range(len(data)), key=data.__getitem__)
        ax.plot(min_i, data[min_i], "o", color=mark_color, markersize=2.5)
        ax.plot(max_i, data[max_i], "o", color=mark_color, markersize=2.5)
    if mark_endpoint:
        ax.plot(x[-1], data[-1], "o", color=accent, markersize=2.5)
    ax.set_xlim(0, len(data) - 1)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    return ax


def minimize_whitespace(ax: Axes, *, x: float = 0.02, y: float = 0.04) -> Axes:
    """Reduce default margins while keeping slight breathing room."""
    ax.margins(x=x, y=y)
    return ax


def finalize_axes(
    ax: Axes,
    *,
    title: str | None = None,
    subtitle: str | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    tight: bool = True,
) -> Axes:
    """Apply final presentation tweaks.

    Omit ``title`` and ``subtitle`` in figures: titles belong in the figure
    legend/caption rather than inside the plot.
    """
    despine(ax)
    minimize_whitespace(ax)

    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if ylabel is not None:
        ax.set_ylabel(ylabel)

    if title:
        ax.set_title(title, loc="left", pad=8, weight="semibold")
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, ha="left", va="bottom")

    # Prefer y-grid only for most charts
    ax.xaxis.grid(False)

    if tight:
        fig = ax.figure
        # A figure with its own layout engine (constrained_layout=True) keeps it.
        if isinstance(fig, Figure) and fig.get_layout_engine() is None:
            try:
                fig.tight_layout(pad=0.4)
            except Exception:
                pass

    return ax
