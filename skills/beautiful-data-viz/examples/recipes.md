# Plot recipes

Patterns to adapt to the dataset. Each one keeps context grey and spends color only where the rules in [../SKILL.md](../SKILL.md) allow it. All recipes start with the same setup:

```python
from pathlib import Path
import sys

import matplotlib.pyplot as plt

SKILL_DIR = Path("path/to/beautiful-data-viz")  # the skill directory of your install
sys.path.insert(0, str(SKILL_DIR))
from assets.beautiful_style import direct_label, finalize_axes, set_beautiful_style

cfg = set_beautiful_style(medium="notebook", background="light")
```

## Time series: grey context, one highlighted series

```python
import matplotlib.dates as mdates

# df has columns: date, value, series; `focus` names the series that carries the finding
fig, ax = plt.subplots(figsize=(8, 4.5), constrained_layout=True)
for name, g in df.sort_values("date").groupby("series"):
    is_focus = name == focus
    color = cfg.accent if is_focus else "#a8a8a8"
    ax.plot(g["date"], g["value"], color=color, linewidth=2 if is_focus else 1, linestyle="-")
    direct_label(ax, g["date"], g["value"], name, color=color if is_focus else None)

locator = mdates.AutoDateLocator()
ax.xaxis.set_major_locator(locator)
ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
finalize_axes(ax, xlabel=None, ylabel="Value (units)", tight=False)
```

The accent appears twice (line and label), and the focus line is also thicker, so the highlight survives greyscale print.

## Ranked dot plot

```python
# df has columns: category, value
df_sorted = df.sort_values("value")

fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
ax.hlines(y=df_sorted["category"], xmin=0, xmax=df_sorted["value"], color="#cccccc", linewidth=1)
ax.plot(df_sorted["value"], df_sorted["category"], "o", color="#333333")

finalize_axes(ax, xlabel="Value (units)", ylabel=None, tight=False)
```

To highlight one category, re-plot its marker with `color=cfg.accent` and a larger `markersize`.

## Heatmap of an ordered quantity

```python
import seaborn as sns

fig, ax = plt.subplots(figsize=(7, 5), constrained_layout=True)
sns.heatmap(matrix, cmap="viridis", ax=ax, cbar_kws={"shrink": 0.8, "label": "Abundance (log10 CPM)"})
finalize_axes(ax, tight=False)
```

Here color encodes magnitude, so a sequential map with monotonic lightness is the right choice. For signed values (fold change), use a diverging map centered on zero; see [../references/palettes.md](../references/palettes.md).

## Sparse vs. dense line plot with confidence intervals

```python
import numpy as np
from assets.beautiful_style import (
    LINE_STYLES,
    MARKERS,
    PALETTES,
    SPARSE_MARKER_THRESHOLD,
)

# series_list: list of dicts with name, x, y, and optional y_low, y_high, band_label
palette = PALETTES["teal_terracotta"]
fig, ax = plt.subplots(figsize=(4.4, 3.0), constrained_layout=True)
face = ax.get_facecolor()

for i, s in enumerate(series_list):
    x, y = np.asarray(s["x"], float), np.asarray(s["y"], float)
    order = np.argsort(x)
    x, y = x[order], y[order]
    color = palette[i % len(palette)]
    marker = MARKERS[i % len(MARKERS)] if len(x) <= SPARSE_MARKER_THRESHOLD else None
    has_band = "y_low" in s and "y_high" in s
    if has_band:
        y_low = np.asarray(s["y_low"], float)[order]
        y_high = np.asarray(s["y_high"], float)[order]
        ax.fill_between(x, y_low, y_high, color=color, alpha=0.22, linewidth=0, zorder=2)
    band_label = s.get("band_label") if has_band else None
    label = f"{s['name']} ({band_label})" if band_label else s["name"]
    ax.plot(
        x, y,
        label=label,
        color=color,
        linestyle=LINE_STYLES[i % len(LINE_STYLES)],
        linewidth=1.8,
        marker=marker,
        markersize=6.0 if marker else 0,
        markerfacecolor=color,
        markeredgecolor=face,
        markeredgewidth=0.9,
        zorder=3,
    )

finalize_axes(ax, xlabel="Sample Size (k)", ylabel="Accuracy (%)", tight=False)
ax.legend(loc="lower right")  # inspect render; if crowded, add y headroom or move above
out_dir = Path("out")
out_dir.mkdir(parents=True, exist_ok=True)
for suffix in ("pdf", "svg", "png"):
    fig.savefig(out_dir / f"ci_curve.{suffix}")
```

Series with `<= 15` points get distinct white/background-haloed markers; denser curves drop markers automatically. Confirm in the rendered PNG that the legend covers zero points, lines, or CI bands.

## Grouped bar plot with hatches and error bars

```python
import numpy as np
from assets.beautiful_style import BAR_HATCHES, PALETTES

# categories: list[str]; series_list: list of dicts with name, y, optional y_err
palette = PALETTES["crimson_navy"]
x = np.arange(len(categories), dtype=float)
n_series = len(series_list)
width = min(0.80, 0.27 * n_series) / n_series

fig, ax = plt.subplots(figsize=(4.6, 3.0), constrained_layout=True)
lowers = []
for i, s in enumerate(series_list):
    y = np.asarray(s["y"], float)
    y_err = np.asarray(s["y_err"], float) if s.get("y_err") is not None else None
    lowers.append(float(np.min(y - y_err if y_err is not None else y)))
    offset = (i - (n_series - 1) / 2.0) * width
    ax.bar(
        x + offset,
        y,
        width=width,
        yerr=y_err,
        capsize=3.5 if y_err is not None else 0,
        label=s["name"],
        color=palette[i % len(palette)],
        alpha=0.88,
        edgecolor="#222222",
        linewidth=0.9,
        hatch=BAR_HATCHES[i % len(BAR_HATCHES)] or None,
        error_kw={"elinewidth": 1.1, "ecolor": "#222222", "capthick": 1.0},
        zorder=3,
    )

ax.set_xticks(x, categories)
ax.tick_params(axis="x", length=0)
if min(lowers) >= 0:
    ax.set_ylim(bottom=0)
ax.yaxis.grid(True, linestyle="--", alpha=0.25)
finalize_axes(ax, xlabel="Benchmark", ylabel="Score (%)", tight=False)
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=n_series)
```

Linear value bars anchor at zero without clipping negative values or error bars, hatches preserve group identity in greyscale print, and `axes.axisbelow = True` keeps the faint y-grid behind the bars.

## Log-log (or log2) scaling plot

```python
import numpy as np
from assets.beautiful_style import LINE_STYLES, MARKERS, SPARSE_MARKER_THRESHOLD

fig, ax = plt.subplots(figsize=(4.4, 3.0), constrained_layout=True)
face = ax.get_facecolor()
for i, s in enumerate(series_list):
    x, y = np.asarray(s["x"], float), np.asarray(s["y"], float)
    if np.any(x <= 0) or np.any(y <= 0):
        raise ValueError(f"Log-log series {s['name']!r} contains nonpositive values.")
    order = np.argsort(x)
    x, y = x[order], y[order]
    marker = MARKERS[i % len(MARKERS)] if len(x) <= SPARSE_MARKER_THRESHOLD else None
    ax.plot(
        x, y,
        label=s["name"],
        linestyle=LINE_STYLES[i % len(LINE_STYLES)],
        marker=marker,
        markersize=6.0 if marker else 0,
        markeredgecolor=face,
        markeredgewidth=0.9,
        zorder=3,
    )

ax.set_xscale("log", base=10)
ax.set_yscale("log", base=10)
# For log2 axes with explicit ticks, format cleanly:
# from matplotlib.ticker import FuncFormatter
# ticks = [1, 2, 4, 8, 16, 32]
# ax.set_xscale("log", base=2); ax.set_xticks(ticks)
# ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
finalize_axes(ax, xlabel="Compute Budget (FLOPs)", ylabel="Cross-Entropy Loss", tight=False)
ax.grid(True, which="major", linestyle="--", alpha=0.20)
ax.legend(loc="best")
```
