"""Exercise the paired example and verifier as separate commands."""

import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[1] / "skills" / "beautiful-data-viz"
VERIFY = SKILL / "scripts" / "verify_paired.py"
PLOT = SKILL / "examples" / "paired.py"
STUDY = """unit,visit,replicate,value_g_l
b,after,1,2
a,before,1,2
a,before,2,4
a,before,3,
c,before,1,6
a,after,1,8
b,before,1,3
c,after,1,
d,after,1,
"""


def verify(source: Path, svg: Path, caption: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["uv", "run", "--script", VERIFY, source, svg, caption],
        capture_output=True,
        text=True,
        check=False,
    )


def test_unsupported_format_is_not_a_pass(tmp_path: Path) -> None:
    source = tmp_path / "study.csv"
    source.write_text(STUDY, encoding="utf-8")
    check = verify(source, tmp_path / "plot.png", tmp_path / "caption.txt")
    assert check.returncode != 0
    assert "unsupported format" in check.stderr


@pytest.fixture(scope="module")
def exported(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("paired")
    source = folder / "study.csv"
    source.write_text(STUDY, encoding="utf-8")
    subprocess.run(["uv", "run", "--script", PLOT, source, "--out", folder], check=True)
    return folder


def test_verify_export(exported: Path) -> None:
    caption = exported / "caption.txt"
    assert caption.read_text(encoding="utf-8").strip() == (
        "Complete pairs 2/4. Median change 2 g/L (IQR 0.5 to 3.5 g/L)."
    )
    check = verify(exported / "study.csv", exported / "stacked.svg", caption)
    assert check.returncode == 0, check.stderr
    assert "before=3 after=2 delta=2 median=1 iqr=2" in check.stdout


def test_incorrect_visible_count(exported: Path, tmp_path: Path) -> None:
    svg = tmp_path / "counts.svg"
    original = (exported / "stacked.svg").read_text(encoding="utf-8")
    svg.write_text(original.replace(">n=3<", ">n=30<", 1), encoding="utf-8")
    check = verify(exported / "study.csv", svg, exported / "caption.txt")
    assert check.returncode != 0
    assert "labels" in check.stderr


def test_incorrect_denominator(exported: Path, tmp_path: Path) -> None:
    caption = tmp_path / "caption.txt"
    original = (exported / "caption.txt").read_text(encoding="utf-8")
    caption.write_text(original.replace("2/4", "2/3"), encoding="utf-8")
    check = verify(exported / "study.csv", exported / "stacked.svg", caption)
    assert check.returncode != 0
    assert "caption mismatch" in check.stderr


@pytest.mark.parametrize("series", ["before", "delta", "iqr"])
def test_moved_mark(exported: Path, tmp_path: Path, series: str) -> None:
    svg = tmp_path / "moved.svg"
    figure = ET.parse(exported / "stacked.svg")
    mark = figure.find(f".//*[@id='{series}']//{{*}}use")
    assert mark is not None
    mark.set("y", str(float(mark.attrib["y"]) + 1))
    figure.write(svg, encoding="utf-8")
    check = verify(exported / "study.csv", svg, exported / "caption.txt")
    assert check.returncode != 0
    assert f"{series} mark" in check.stderr


def test_inconsistent_scale(exported: Path, tmp_path: Path) -> None:
    svg = tmp_path / "scale.svg"
    figure = ET.parse(exported / "stacked.svg")
    ticks = [
        group
        for group in figure.findall(".//*[@id='levels']//{*}g")
        if group.get("id", "").startswith("ytick_")
    ]
    assert len(ticks) >= 3
    label = ticks[1].find(".//{*}text")
    assert label is not None
    label.text = "1000"
    figure.write(svg, encoding="utf-8")
    check = verify(exported / "study.csv", svg, exported / "caption.txt")
    assert check.returncode != 0
    assert "tick at" in check.stderr


def test_duplicate_header(tmp_path: Path) -> None:
    source = tmp_path / "study.csv"
    source.write_text(
        "unit,visit,replicate,value_g_l,value_g_l\na,before,1,9,1\n",
        encoding="utf-8",
    )
    check = verify(source, tmp_path / "plot.svg", tmp_path / "caption.txt")
    assert check.returncode != 0
    assert "expected CSV header" in check.stderr


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ("", "Complete pairs 2/2. Median change 0.105 g/L (IQR 0.102 to 0.108 g/L)."),
        (
            "c,before,1,0.1\nc,before,2,0.2\nc,after,1,0.15\n",
            "Complete pairs 3/3. Median change 0.1 g/L (IQR 0.05 to 0.105 g/L).",
        ),
    ],
)
def test_decimal_repeats_and_quartile_ties(
    tmp_path: Path, extra: str, expected: str
) -> None:
    source = tmp_path / "study.csv"
    source.write_text(
        "unit,visit,replicate,value_g_l\n"
        "a,before,1,0\na,after,1,0.10\nb,before,1,0\nb,after,1,0.11\n" + extra,
        encoding="utf-8",
    )
    caption = tmp_path / "caption.txt"
    subprocess.run(
        ["uv", "run", "--script", PLOT, source, "--out", tmp_path], check=True
    )
    assert caption.read_text(encoding="utf-8").strip() == expected
    check = verify(source, tmp_path / "stacked.svg", caption)
    assert check.returncode == 0, check.stderr
    if extra:
        assert "1 unchanged" in (tmp_path / "alt.txt").read_text(encoding="utf-8")
