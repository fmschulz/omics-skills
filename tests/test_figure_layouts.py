"""Regression tests at the saved figure boundary."""

import csv
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[1] / "skills" / "beautiful-data-viz"
GROWTH = SKILL / "scripts" / "export_fixture.py"
PAIRED = SKILL / "examples" / "paired.py"
STUDY = SKILL / "fixtures" / "paired_test.csv"


def run_script(script: Path, *args: Path | str):
    return subprocess.run(
        ["uv", "run", "--script", script, *args],
        check=True,
        capture_output=True,
        text=True,
    )


def test_column_width_and_end_labels(tmp_path: Path):
    study = tmp_path / "growth.csv"
    study.write_text(
        "day,control_g_l,treatment_g_l,third_g_l\n"
        "0,0.1,0.3,0.2\n1,0.2,0.4,0.1\n2,0.5,0.5,0.4999\n",
        encoding="utf-8",
    )
    run_script(GROWTH, study, "--out", tmp_path / "plot")
    # Read PDF coordinates independently of the live Matplotlib canvas.
    check = subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "--with",
            "pymupdf>=1.25.3",
            "python",
            "-c",
            """
import json, sys, pymupdf
with pymupdf.open(sys.argv[1]) as doc:
    page = doc[0]
    boxes = [list(page.search_for(word)[0]) for word in sys.argv[2:]]
    # Short open curves end just left of the label column.
    leaders = [d for d in page.get_drawings() if len(d['items']) == 1
               and d['items'][0][0] == 'c' and d['rect'].height > 3]
    minimum = min(s['size'] for s in page.get_texttrace())
    print(json.dumps([page.rect.width, minimum, boxes, len(leaders)]))
""",
            tmp_path / "plot.pdf",
            "Control",
            "Treatment",
            "Third",
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    width, smallest, boxes, leaders = json.loads(check.stdout)
    assert width * 25.4 / 72 == pytest.approx(89, abs=0.01)
    assert smallest >= 9
    top, middle, bottom = sorted(boxes, key=lambda box: box[1])
    assert top[3] <= middle[1]
    assert middle[3] <= bottom[1]
    assert max(box[2] for box in boxes) < width
    svg = ET.parse(tmp_path / "plot.svg")
    assert float(svg.getroot().attrib["width"].removesuffix("pt")) == pytest.approx(
        width
    )
    assert leaders >= 2
    # Leaders branch from a shared point. Preserve the three distinct dash patterns.
    styles = {
        path.attrib["style"].partition("stroke-dasharray:")[2].split(";")[0]
        for path in svg.findall(".//{*}path")
        if "Q " in path.get("d", "")
        and "stroke-linecap: round" in path.get("style", "")
    }
    assert len(styles) == 3
    titles = [t.text for t in svg.findall(".//{*}text")]
    assert {"Control", "Treatment", "Third", "Day"} <= set(titles)


@pytest.mark.parametrize("width", ["89", "140"])
def test_last_observed_and_long_label(tmp_path: Path, width: str):
    name = "Unclassified species with a much longer identifier and accession tag"
    study = tmp_path / "growth.csv"
    study.write_text(
        f"day,{name},control\n2,,0.6\n0,0,0.1\n1,0.3,0.4\n",
        encoding="utf-8",
    )
    run_script(GROWTH, study, "--out", tmp_path / "wide", "--width-mm", width)
    proof = tmp_path / "proof"
    run_script(
        SKILL / "scripts" / "preflight.py",
        tmp_path / "wide.pdf",
        "--width-mm",
        width,
        "--out",
        proof,
    )
    report = json.loads((proof / "report.json").read_text(encoding="utf-8"))
    assert report["scale"] == pytest.approx(1.0, abs=0.001)
    assert not report["errors"]
    assert not report["warnings"]
    svg = ET.parse(tmp_path / "wide.svg")
    assert name in " ".join(" ".join(svg.getroot().itertext()).split())


def test_three_proofs_from_same_data(tmp_path: Path):
    run_script(PAIRED, STUDY, "--out", tmp_path)
    assert {p.stem for p in tmp_path.glob("*.svg")} == {
        "side-by-side",
        "stacked",
        "change-first",
    }
    for layout in ("side-by-side", "stacked", "change-first"):
        svg = tmp_path / f"{layout}.svg"
        run_script(
            SKILL / "scripts" / "verify_paired.py", STUDY, svg, tmp_path / "caption.txt"
        )
        assert svg.with_suffix(".pdf").stat().st_size > 1000
        assert svg.with_suffix(".png").stat().st_size > 1000
    root = ET.parse(tmp_path / "stacked.svg")
    before = root.findall(".//{*}g[@id='before']//{*}use")
    # A tied pair keeps its exact value with distinct horizontal positions.
    assert before[0].attrib["y"] == before[1].attrib["y"]
    assert before[0].attrib["x"] != before[1].attrib["x"]


def test_permutation_and_reversal(tmp_path: Path):
    header, *rows = STUDY.read_text(encoding="utf-8").splitlines()
    source = tmp_path / "input.csv"
    source.write_text("\n".join([header, *reversed(rows)]), encoding="utf-8")
    run_script(PAIRED, source, "--out", tmp_path)
    with (tmp_path / "units.csv").open(encoding="utf-8") as handle:
        units = list(csv.DictReader(handle))
    assert units[0]["unit"] == "A"
    assert float(units[0]["before"]) == 1
    caption = (tmp_path / "caption.txt").read_text(encoding="utf-8")
    assert "Complete pairs 4/6. Median change 0.5 g/L" in caption
    alternate = source.read_text(encoding="utf-8").replace("before", "swap")
    source.write_text(
        alternate.replace("after", "before").replace("swap", "after"), encoding="utf-8"
    )
    run_script(PAIRED, source, "--out", tmp_path)
    assert "Median change -0.5 g/L" in (tmp_path / "caption.txt").read_text(
        encoding="utf-8"
    )
    assert "-0.5 g/L" in (tmp_path / "alt.txt").read_text(encoding="utf-8")


def test_raw_units_are_never_replaced(tmp_path: Path):
    source = tmp_path / "units.csv"
    source.write_bytes(STUDY.read_bytes())
    with pytest.raises(subprocess.CalledProcessError) as error:
        run_script(PAIRED, source, "--out", tmp_path)
    assert "input" in error.value.stderr
    assert source.read_bytes() == STUDY.read_bytes()


def test_missing_visit_and_ambiguous_key(tmp_path: Path):
    source = tmp_path / "input.csv"
    source.write_text(
        "unit,visit,replicate,value_g_l\na,before,1,0\nb,after,1,\n", encoding="utf-8"
    )
    run_script(PAIRED, source, "--out", tmp_path)
    assert "Complete pairs 0/2. No paired change" in (
        tmp_path / "caption.txt"
    ).read_text(encoding="utf-8")
    run_script(
        SKILL / "scripts" / "verify_paired.py",
        source,
        tmp_path / "stacked.svg",
        tmp_path / "caption.txt",
    )
    with source.open("a", encoding="utf-8") as handle:
        handle.write("a,before,1,4\n")
    with pytest.raises(subprocess.CalledProcessError) as error:
        run_script(PAIRED, source, "--out", tmp_path)
    assert "duplicate" in error.value.stderr.lower()
