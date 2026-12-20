#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["defusedxml==0.7.1"]
# ///
"""Check paired.py's SVG marker heights and caption against its source CSV."""

import argparse
import csv
import math
from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import mean
from typing import NamedTuple
from xml.etree.ElementTree import Element, ParseError

from defusedxml.ElementTree import parse

# Matplotlib rounds coordinates to six decimal places in SVG points.
TOLERANCE_PT = 1e-4


class Evidence(NamedTuple):
    """Marker values in unit order and the caption implied by the study."""

    levels: dict[str, list[float]]
    changes: dict[str, list[float]]
    caption: str


def _read_study(path: Path) -> dict[tuple[str, str], list[Decimal]]:
    readings = defaultdict(list)
    seen = set()
    with path.open(encoding="utf-8", newline="") as handle:
        rows = csv.reader(handle, strict=True)
        if next(rows, []) != ["unit", "visit", "replicate", "value_g_l"]:
            raise ValueError("expected CSV header unit,visit,replicate,value_g_l")
        for row in filter(bool, rows):
            if len(row) != 4:
                raise ValueError(f"wrong field count on line {rows.line_num}")
            unit, visit, replicate, value = row
            key = (unit, visit, replicate)
            if not unit or visit not in ("before", "after") or not replicate:
                raise ValueError(f"invalid key on line {rows.line_num}")
            if key in seen:
                raise ValueError(f"duplicate replicate on line {rows.line_num}")
            seen.add(key)
            values = readings[unit, visit]  # Blank visits still count toward total.
            if value.strip():
                _finite(value)
                values.append(Decimal(value))
    if not readings:
        raise ValueError("empty study")
    return readings


def _expected(path: Path) -> Evidence:
    readings = _read_study(path)
    units = sorted({unit for unit, _ in readings})
    means = {key: mean(values) for key, values in readings.items() if values}
    levels = {
        visit: [float(means[u, visit]) for u in units if (u, visit) in means]
        for visit in ("before", "after")
    }
    delta = [
        means[u, "after"] - means[u, "before"]
        for u in units
        if (u, "before") in means and (u, "after") in means
    ]
    prefix = f"Complete pairs {len(delta)}/{len(units)}. "
    if not delta:
        return Evidence(
            levels,
            {"delta": [], "median": [], "iqr": []},
            prefix + "No paired change available.",
        )
    ordered = sorted(delta)

    def quartile(k: int) -> Decimal:
        """Interpolate at rank k(n - 1)/4 independently of the plotter."""
        i, remainder = divmod(k * (len(ordered) - 1), 4)
        if not remainder:
            return ordered[i]
        return ordered[i] + (ordered[i + 1] - ordered[i]) * remainder / 4

    q1, median, q3 = map(quartile, (1, 2, 3))
    changes = {
        "delta": list(map(float, delta)),
        "median": [float(median)],
        "iqr": [float(q1), float(q3)],
    }
    q1, median, q3 = (v.normalize() for v in (q1, median, q3))
    caption = f"Median change {median:.3g} g/L (IQR {q1:.3g} to {q3:.3g} g/L)."
    return Evidence(levels, changes, prefix + caption)


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("nonfinite measurement or coordinate")
    return value


def _scale(axis: Element) -> Callable[[float], float]:
    ticks = []
    for group in axis.iterfind(".//{*}g"):
        if not group.get("id", "").startswith("ytick_"):
            continue
        mark = group.find(".//{*}use")
        label = group.findtext(".//{*}text")
        if mark is None or not label:
            raise ValueError("unsupported SVG tick format")
        ticks.append((_finite(mark.attrib["y"]), _finite(label.replace("\u2212", "-"))))
    if len(ticks) < 2:
        raise ValueError("unsupported SVG: need two numeric y ticks")
    y0, low = ticks[0]
    y1, high = ticks[-1]
    if low >= high or y0 <= y1:
        raise ValueError("unsupported SVG axis direction")
    slope = (y1 - y0) / (high - low)

    def position(value: float) -> float:
        return y0 + (value - low) * slope

    for y, value in ticks[1:-1]:
        if abs(y - position(value)) > TOLERANCE_PT:
            raise ValueError(f"tick at {value:g} disagrees with linear scale")
    return position


def _check_labels(axis: Element, panel: str, series: dict[str, list[float]]) -> None:
    if not any(series.values()):
        if "No data" not in axis.itertext():
            raise ValueError(f"{panel} lacks a no-data label")
        return
    labels = [
        text.text
        for tick in axis.iterfind(".//{*}g")
        if tick.get("id", "").startswith("xtick_")
        for text in tick.iterfind(".//{*}text")
    ]
    if panel == "levels":
        expected = [
            "Before",
            f"n={len(series['before'])}",
            "After",
            f"n={len(series['after'])}",
        ]
    else:
        expected = ["Pairs", f"n={len(series['delta'])}", "Median", "and IQR"]
    if labels != expected:
        raise ValueError(f"{panel} labels disagree with source, expected {expected}")


def _check_panel(root: Element, panel: str, series: dict[str, list[float]]) -> None:
    axes = root.findall(f".//{{*}}g[@id='{panel}']")
    if len(axes) != 1:
        raise ValueError(f"unsupported SVG: expected one {panel} panel")
    axis = axes[0]
    _check_labels(axis, panel, series)
    position = _scale(axis) if any(series.values()) else None
    for name, values in series.items():
        marks = axis.findall(f".//{{*}}g[@id='{name}']//{{*}}use")
        if len(marks) != len(values):
            raise ValueError(
                f"{name}: expected {len(values)} marks, found {len(marks)}"
            )
        if position is None:
            continue
        for index, (mark, value) in enumerate(zip(marks, values, strict=True), 1):
            y = _finite(mark.attrib["y"])
            expected = position(value)
            if not math.isclose(y, expected, abs_tol=TOLERANCE_PT, rel_tol=0):
                raise ValueError(
                    f"{name} mark {index}: expected {expected:.6f} pt, got {y:.6f} pt"
                )


def main() -> int:
    """Report counts only after both panels and the caption pass."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("svg", type=Path)
    parser.add_argument("caption", type=Path)
    args = parser.parse_args()
    if args.svg.suffix.lower() != ".svg":
        parser.error("unsupported format: supply the paired example's editable SVG")
    try:
        evidence = _expected(args.study)
        root = parse(args.svg).getroot()
        _check_panel(root, "levels", evidence.levels)
        _check_panel(root, "changes", evidence.changes)
        if args.caption.read_text(encoding="utf-8").strip() != evidence.caption:
            parser.error(f"caption mismatch: expected {evidence.caption}")
    except (
        OSError,
        ValueError,
        KeyError,
        csv.Error,
        ParseError,
        InvalidOperation,
    ) as error:
        parser.error(str(error))
    series = evidence.levels | evidence.changes
    counts = " ".join(f"{name}={len(values)}" for name, values in series.items())
    print(
        f"Checked {counts} and caption. {evidence.caption} Tolerance {TOLERANCE_PT} pt."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
