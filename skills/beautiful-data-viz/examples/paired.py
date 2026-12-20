#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib>=3.11"]
# ///
"""Compare three layouts of paired growth and within-unit changes at print size."""

import argparse
import csv
import math
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import quantiles
from typing import NamedTuple

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from assets.beautiful_style import set_beautiful_style  # Portable skill.

VISITS = ("before", "after")
LAYOUTS = ("side-by-side", "stacked", "change-first")


class Unit(NamedTuple):
    """One independent unit after averaging measured technical replicates."""

    unit: str
    before: Decimal | None
    after: Decimal | None

    @property
    def delta(self) -> Decimal | None:
        """After minus before, defined only for complete pairs."""
        if self.before is None or self.after is None:
            return None
        return self.after - self.before


def read_units(source: Path) -> list[Unit]:
    """Retain incomplete units and reject duplicate measurements."""
    units = set()
    keys = set()
    groups = defaultdict(list)
    with source.open(encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle, strict=True)
        if rows.fieldnames != ["unit", "visit", "replicate", "value_g_l"]:
            raise ValueError("expected unit,visit,replicate,value_g_l")
        for row in rows:
            unit, visit, replicate = row["unit"], row["visit"], row["replicate"]
            if not unit or visit not in VISITS or not replicate:
                raise ValueError(f"invalid measurement key on line {rows.line_num}")
            key = unit, visit, replicate
            if key in keys:
                raise ValueError(f"duplicate replicate on line {rows.line_num}")
            keys.add(key)
            units.add(unit)
            if None in row or row["value_g_l"] is None:
                raise ValueError(f"wrong field count on line {rows.line_num}")
            if row["value_g_l"].strip():
                value = Decimal(row["value_g_l"])
                if not value.is_finite() or not math.isfinite(float(value)):
                    raise ValueError(f"nonfinite growth on line {rows.line_num}")
                groups[unit, visit].append(value)
    if not units:
        raise ValueError("empty study")
    means = {k: sum(v) / len(v) for k, v in groups.items()}
    return [
        Unit(u, means.get((u, "before")), means.get((u, "after")))
        for u in sorted(units)
    ]


def _positions(ax: Axes, column: int, values: dict[str, float]) -> dict[str, float]:
    """Spread colliding circles across the category in physical units."""
    gap = 6 * ax.figure.dpi / 72
    pixels = ax.transData.transform([(column, v) for v in values.values()])
    center = float(pixels[0, 0])
    lanes: list[float] = []
    indices = {}
    for unit, y in sorted(zip(values, pixels[:, 1], strict=True), key=lambda p: p[1]):
        lane = next((i for i, last in enumerate(lanes) if y - last >= gap), len(lanes))
        if lane == len(lanes):
            lanes.append(y)
        lanes[lane] = y
        indices[unit] = lane
    dx = float(ax.transData.inverted().transform((center + gap, 0))[0]) - column
    if dx * len(lanes) > 0.8:
        raise ValueError(
            "too many coincident points for this width, use a counted stack"
        )
    return {u: column + dx * (i - (len(lanes) - 1) / 2) for u, i in indices.items()}


def _frame(ax: Axes, name: str, values: list[float], ticks: list[str]) -> None:
    ax.set_gid(name)
    ax.set_xlim(-0.5, 1.5)
    ax.set_xticks([0, 1], ticks)
    ax.tick_params(axis="x", length=0)
    ax.set_ylabel("Growth (g/L)" if name == "levels" else "Change (g/L)")
    if not values:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.text(0.5, 0.5, "No data", transform=ax.transAxes, ha="center")
        return
    low, high = min(values), max(values)
    margin = 0.12 * (high - low) if low != high else 0.1 * (abs(low) or 1)
    ax.set_ylim(low - margin, high + margin)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5, min_n_ticks=3))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:.12g}"))


def _points(
    ax: Axes, name: str, column: int, values: dict[str, float]
) -> dict[str, float]:
    if not values:
        return {}
    positions = _positions(ax, column, values)
    ax.plot(
        [positions[u] for u in values],
        list(values.values()),
        "o",
        color="#333333",
        markersize=5,
        markeredgewidth=0.6,
        markeredgecolor="white",
        gid=name,
        zorder=3,
    )
    return positions


def _quartiles(delta: list[Decimal]) -> tuple[Decimal, Decimal, Decimal]:
    """Keep decimal precision until drawing or rounding the caption."""
    if len(delta) == 1:
        return delta[0], delta[0], delta[0]
    low, median, high = quantiles(delta, method="inclusive")
    return low, median, high


def plot_pairs(units: list[Unit], layout: str, width_mm: float) -> Figure:
    """Fix the comparison and scales across alternative reading orders."""
    before = {u.unit: float(u.before) for u in units if u.before is not None}
    after = {u.unit: float(u.after) for u in units if u.after is not None}
    paired = {u.unit: u.delta for u in units if u.delta is not None}
    delta = {key: float(value) for key, value in paired.items()}
    stacked = layout == "stacked"
    size = (width_mm / 25.4, (118 if stacked else 67) / 25.4)
    fig, panels = plt.subplots(
        2 if stacked else 1, 1 if stacked else 2, figsize=size, layout="constrained"
    )
    for ax, letter in zip(panels, "AB", strict=True):
        ax.text(0, 1.04, letter, transform=ax.transAxes, weight="bold")
    levels, changes = panels[::-1] if layout == "change-first" else panels
    _frame(
        levels,
        "levels",
        [*before.values(), *after.values()],
        [f"Before\nn={len(before)}", f"After\nn={len(after)}"],
    )
    _frame(
        changes,
        "changes",
        [0, *delta.values()] if delta else [],
        [f"Pairs\nn={len(delta)}", "Median\nand IQR"],
    )
    fig.draw_without_rendering()
    left = _points(levels, "before", 0, before)
    right = _points(levels, "after", 1, after)
    for unit in delta:
        levels.plot(
            [left[unit], right[unit]],
            [before[unit], after[unit]],
            "-",
            color="#909090",
            linewidth=0.9,
        )
    if delta:
        changes.axhline(0, color="#999999", linestyle=":", linewidth=0.8)
        _points(changes, "delta", 0, delta)
        low, median, high = map(float, _quartiles(list(paired.values())))
        changes.plot(
            [1, 1], [low, high], "_-", color="#333333", markersize=10, gid="iqr"
        )
        changes.plot([1], [median], "D", color="#111111", markersize=5, gid="median")
    return fig


def _write_summary(units: list[Unit], out: Path) -> None:
    with (out / "units.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["unit", "before", "after", "delta"])
        writer.writerows((*u, u.delta) for u in units)
    delta = [u.delta for u in units if u.delta is not None]
    caption = f"Complete pairs {len(delta)}/{len(units)}. "
    if delta:
        low, median, high = (v.normalize() for v in _quartiles(delta))
        caption += f"Median change {median:.3g} g/L (IQR {low:.3g} to {high:.3g} g/L)."
    else:
        caption += "No paired change available."
    (out / "caption.txt").write_text(caption + "\n", encoding="utf-8")
    alt = "Growth before and after, with a line per complete pair. "
    if delta:
        alt += (
            f"{sum(v > 0 for v in delta)} increased, "
            f"{sum(v < 0 for v in delta)} decreased, "
            f"{delta.count(Decimal(0))} unchanged. "
        )
    (out / "alt.txt").write_text(alt + caption + "\n", encoding="utf-8")


def main() -> int:
    """Render all three candidates from the same keyed study."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--width-mm", type=float, default=89)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 0 < args.width_mm <= 600:
        parser.error("expected a positive print width up to 600 mm")
    set_beautiful_style(medium="paper")
    try:
        units = read_units(args.study)
        table = args.out / "units.csv"
        if table.exists() and table.samefile(args.study):
            parser.error(
                "units.csv would replace the input, choose another output directory"
            )
        args.out.mkdir(parents=True, exist_ok=True)
        _write_summary(units, args.out)
        for layout in LAYOUTS:
            fig = plot_pairs(units, layout, args.width_mm)
            for suffix in ("pdf", "svg", "png"):
                fig.savefig(args.out / f"{layout}.{suffix}")
            plt.close(fig)
    except (OSError, csv.Error, ValueError, InvalidOperation) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
