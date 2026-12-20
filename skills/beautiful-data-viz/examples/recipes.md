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

## Print size and end labels

For a paper, call `set_beautiful_style(medium="paper")` before creating the figure. Use `figsize=(width_mm / 25.4, height_mm / 25.4)`. Allow space for the labels with constrained layout. Keep the page size when saving. Use the [PDF check](../references/checklist.md#8-export-and-visual-inspection) at the intended width. If the text is too small, lay out the figure again at that width.

Call `direct_label` once per series in chronological order. It places the labels in endpoint order, adds leaders where needed and leaves the measurements untouched. Use the same `label` in `plot` and `direct_label` so leaders repeat the line pattern at a tie. Long names wrap at word boundaries. Use an external key if the column cannot fit, or provide a short unambiguous label for an indivisible identifier. Check the longest realistic name in the final PDF.

## Paired observations and alternative layouts

[paired.py](paired.py) reads growth in g/L. Each input row has a stable `unit` ID, a `visit` of `before` or `after`, a technical `replicate` ID and a `value_g_l`. Write to a separate output directory so the derived `units.csv` cannot replace the input. Leave a missing value blank. Give units that missed both visits a blank row if they belong in the denominator. The example rejects duplicate keys, averages measured repeats per unit and visit, then gives each complete pair equal weight. Only complete pairs have a connecting line. The example uses decimal measurements for repeat means and changes. It rounds the caption to three significant digits, with exact ties going to the even digit. A horizontal offset separates coincident points without changing the measured value. Check the unit-level table against the raw rows.

Run from the skill directory. The [synthetic input](../fixtures/paired_test.csv) exercises ties, technical repeats and missing visits. Use it only for testing. Replace the input and adapt the units and design before plotting a study.

```bash
uv run --script examples/paired.py fixtures/paired_test.csv --out build/paired
uv run --script scripts/verify_paired.py fixtures/paired_test.csv build/paired/stacked.svg build/paired/caption.txt
uv run --script scripts/preflight.py build/paired/stacked.pdf --width-mm 89 --out build/paired/proof
```

Compare the same data at the intended width. The side-by-side version puts the paired values beside their differences. The stacked version gives both panels the full width. The change-first version leads with the median and interquartile range (IQR). Keep the same scales for matching quantities. Hide the caption and ask which layout makes it easiest to identify the direction of change, an exception and the number of complete pairs. Reject a layout if labels collide or a missing visit looks measured. Deliver the selected version and explain the choice.

[verify_paired.py](../scripts/verify_paired.py) independently reads the CSV and uses printed linear ticks and marker positions in the example SVG to check unit means, differences, printed sample counts, the median, IQR endpoints and the caption. Use the matching SVG for each layout. The audit covers this recipe only. Inspect connectors, point visibility and alt text yourself. Adapt the check to the estimator and export format of a new analysis.

## Time series: grey context, one highlighted series

```python
import matplotlib.dates as mdates

# df has columns: date, value, series; `focus` names the series that carries the finding
fig, ax = plt.subplots(figsize=(8, 4.5), constrained_layout=True)
# Supply the planned visit schedule as a sorted sequence of dates named visits.
for name, g in df.groupby("series"):
    g = g.set_index("date").reindex(visits).rename_axis("date").reset_index()
    is_focus = name == focus
    color = cfg.accent if is_focus else "#a8a8a8"
    ax.plot(g["date"], g["value"], label=name, color=color, linewidth=2 if is_focus else 1)
    direct_label(ax, g["date"], g["value"], name, color=color if is_focus else None)

locator = mdates.AutoDateLocator()
ax.xaxis.set_major_locator(locator)
ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))
finalize_axes(ax, xlabel=None, ylabel="Value (units)", tight=False)
```

Reindexing leaves a gap at a missed visit. Do this per unit and series if individual schedules differ. A missing value is distinct from zero. Label the last observed point. The heavier focus line stays visible in greyscale.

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
