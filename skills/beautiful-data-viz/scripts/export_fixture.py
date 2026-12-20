#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["matplotlib>=3.11"]
# ///
"""Export the bundled growth-curve fixture to PNG, SVG, and PDF."""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

import matplotlib.pyplot as plt

Y_LABEL = "Growth (g/L)"  # unit of the fixture columns *_g_l
SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL))
from assets.beautiful_style import (  # noqa: E402  # Portable skill.
    MARKERS,
    SPARSE_MARKER_THRESHOLD,
    direct_label,
    finalize_axes,
    set_beautiful_style,
)


def main() -> int:
    """Save a growth curve on a fixed paper canvas."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width-mm", type=float, default=89, help="Placed width in mm")
    parser.add_argument("data", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="Output path without suffix")
    parser.add_argument("--background", choices=("light", "dark"), default="light")
    args = parser.parse_args()
    if not 0 < args.width_mm <= 600:
        parser.error("expected a positive print width up to 600 mm")
    with args.data.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        parser.error("fixture has no rows")
    columns = list(rows[0])
    rows.sort(key=lambda row: float(row[columns[0]]))
    x = [float(row[columns[0]]) for row in rows]
    if len(set(x)) != len(x) or not all(map(math.isfinite, x)):
        parser.error("expected unique, finite days")
    set_beautiful_style(medium="paper", background=args.background)
    fig, ax = plt.subplots(figsize=(args.width_mm / 25.4, 2.4), layout="constrained")
    for index, column in enumerate(columns[1:]):
        y = [float(row[column]) if row[column].strip() else math.nan for row in rows]
        if not any(map(math.isfinite, y)):
            parser.error(f"no measurements for {column}")
        marker = (
            MARKERS[index % len(MARKERS)] if len(x) <= SPARSE_MARKER_THRESHOLD else None
        )
        name = column.removesuffix("_g_l").replace("_", " ")
        label = name[:1].upper() + name[1:]
        ax.plot(
            x,
            y,
            label=label,
            marker=marker,
            markeredgecolor=ax.get_facecolor(),
            markeredgewidth=0.6,
        )
        direct_label(ax, x, y, label)
    finalize_axes(
        ax, xlabel="Day" if columns[0] == "day" else columns[0], ylabel=Y_LABEL
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "svg", "pdf"):
        fig.savefig(args.out.with_suffix(f".{suffix}"), facecolor=fig.get_facecolor())
    metadata = {
        "ylabel": ax.get_ylabel(),
        "text_color": plt.rcParams["text.color"],
        "annotation_colors": [text.get_color() for text in ax.texts],
        "line_colors": [line.get_color() for line in ax.lines],
    }
    args.out.with_suffix(".json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    plt.close(fig)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
