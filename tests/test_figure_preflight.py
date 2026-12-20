"""Exercise final placement and proof colors through the standalone CLI."""

import json
import subprocess
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[1] / "skills" / "beautiful-data-viz"
SCRIPT = SKILL / "scripts" / "preflight.py"
FONT = SKILL / "assets" / "fonts" / "IBMPlexSans-Regular.ttf"


@pytest.fixture
def figures(tmp_path: Path) -> Path:
    """Create two-inch PDFs with known geometry and a red swatch."""
    subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "--with",
            "pymupdf>=1.25.3",
            "python",
            "-c",
            """
import sys
import pymupdf
pdf = pymupdf.open()
page = pdf.new_page(width=144, height=72)
page.draw_rect((0, 0, 12, 12), color=None, fill=(1, 0, 0))
page.draw_line((10, 50), (90, 50), width=0.25)
page.get_pixmap().save("swatch.png")
pdf.save("empty.pdf")
font = dict(fontname="plex", fontfile=sys.argv[1], fontsize=9)
page.insert_text((10, 30), "Label", **font)
pdf.save("good.pdf")
page.insert_text((11, 31), "Other", **font)
pdf.save("overlap.pdf")
page.insert_text((135, 60), "Clipped")
pdf.save("bad.pdf")
pdf.new_page()
pdf.save("multi.pdf")
""",
            str(FONT),
        ],
        cwd=tmp_path,
        check=True,
    )
    return tmp_path


def _run(
    folder: Path, name: str, width: float = 50.8
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "uv",
            "run",
            "--script",
            str(SCRIPT),
            name,
            "--width-mm",
            str(width),
            "--out",
            "proof",
        ],
        cwd=folder,
        capture_output=True,
        text=True,
        check=False,
    )


def test_proofs_preserve_background_and_transform_red_in_linear_rgb(
    figures: Path,
) -> None:
    run = _run(figures, "good.pdf")
    assert run.returncode == 0, run.stderr
    subprocess.run(
        [
            "uv",
            "run",
            "--no-project",
            "--with",
            "pillow",
            "python",
            "-c",
            """
from PIL import Image
for name, rgb in {
    "original": (255, 0, 0), "grayscale": (127, 127, 127),
    "protan": (109, 95, 0), "deutan": (163, 144, 0), "tritan": (255, 0, 15),
}.items():
    with Image.open(name + ".png") as image:
        assert image.size == (600, 300)
        assert abs(image.info["dpi"][0] - 300) < 0.1
        assert image.getpixel((599, 299)) == (255, 255, 255)
        pixel = image.getpixel((10, 10))
        assert max(abs(a-b) for a,b in zip(pixel, rgb)) <= 1, (name, pixel)
""",
        ],
        cwd=figures / "proof",
        check=True,
    )


def test_png_proofs_do_not_claim_vector_inspection(figures: Path) -> None:
    run = _run(figures, "swatch.png")
    assert run.returncode == 0, run.stderr
    report = json.loads((figures / "proof/report.json").read_text(encoding="utf-8"))
    assert "unavailable" in report["warnings"][0]
    assert "min_font_pt" not in report
    assert (figures / "proof/tritan.png").is_file()


def test_reduced_placement_fails_both_minima(figures: Path) -> None:
    run = _run(figures, "good.pdf", 25.4)
    assert run.returncode == 1, run.stderr
    report = json.loads((figures / "proof/report.json").read_text(encoding="utf-8"))
    assert report["scale"] == pytest.approx(0.5)
    assert report["min_font_pt"] == pytest.approx(4.5)
    assert report["min_stroke_pt"] == pytest.approx(0.125)
    assert len(report["errors"]) == 2
    assert (figures / "proof/original.png").is_file()


def test_clipping_and_unembedded_font_fail(figures: Path) -> None:
    run = _run(figures, "bad.pdf")
    assert run.returncode == 1, run.stderr
    errors = json.loads((figures / "proof/report.json").read_text(encoding="utf-8"))[
        "errors"
    ]
    assert any("Helvetica" in message for message in errors)
    assert any("clip" in message.lower() for message in errors)


def test_overlap_needs_review(figures: Path) -> None:
    run = _run(figures, "overlap.pdf")
    assert run.returncode == 0, run.stderr
    report = json.loads((figures / "proof/report.json").read_text(encoding="utf-8"))
    assert "overlap" in report["warnings"][0].lower()


def test_no_inspectable_text_fails(figures: Path) -> None:
    run = _run(figures, "empty.pdf")
    assert run.returncode == 1, run.stderr
    assert "text" in (figures / "proof/report.json").read_text(encoding="utf-8").lower()


@pytest.mark.parametrize(
    ("name", "width"),
    [("good.pdf", 1e9), ("good.pdf", float("nan")), ("multi.pdf", 50.8)],
)
def test_invalid_input_stops_before_render(
    figures: Path, name: str, width: float
) -> None:
    run = _run(figures, name, width)
    assert run.returncode == 2, run.stderr
    assert "error:" in run.stderr
    assert not (figures / "proof").exists()
