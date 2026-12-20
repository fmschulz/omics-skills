#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pymupdf>=1.25.3", "numpy>=1.26", "pillow>=10"]
# ///
"""Check a single-page PDF at print width or render color proofs from a PNG."""

import argparse
import json
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

DPI = 300
# Machado et al. (2009), severity 100, linear sRGB. Coefficients verified against
# https://github.com/njsmith/colorspacious/blob/master/colorspacious/cvd.py
MATRICES = {
    "grayscale": [[0.2126, 0.7152, 0.0722]] * 3,
    "protan": [
        [0.152286, 1.052583, -0.204868],
        [0.114503, 0.786281, 0.099216],
        [-0.003882, -0.048116, 1.051998],
    ],
    "deutan": [
        [0.367322, 0.860646, -0.227968],
        [0.280085, 0.672501, 0.047413],
        [-0.011820, 0.042940, 0.968881],
    ],
    "tritan": [
        [1.255528, -0.076749, -0.178779],
        [-0.078411, 0.930809, 0.147602],
        [0.004733, 0.691367, 0.303900],
    ],
}


def _write_proofs(page: pymupdf.Page, scale: float, out: Path) -> None:
    zoom = scale * DPI / 72
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    pixels = np.frombuffer(pixmap.samples, np.uint8).reshape(
        pixmap.height, pixmap.width, 3
    )
    Image.fromarray(pixels).save(out / "original.png", dpi=(DPI, DPI))
    levels = np.arange(256, dtype=np.float32) / 255
    linear = np.where(
        levels <= 0.04045, levels / 12.92, ((levels + 0.055) / 1.055) ** 2.4
    )
    proof = np.empty_like(pixels)
    for name, matrix in MATRICES.items():
        # Limit floating-point intermediates to a strip of the proof.
        transform = np.asarray(matrix, dtype=np.float32).T
        for row in range(0, pixmap.height, 64):
            rgb = np.clip(linear[pixels[row : row + 64]] @ transform, 0, 1)
            encoded = np.where(
                rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055
            )
            proof[row : row + 64] = np.rint(encoded * 255)
        Image.fromarray(proof).save(out / f"{name}.png", dpi=(DPI, DPI))


def _overlap_warnings(boxes: list[pymupdf.Rect]) -> list[str]:
    active = []
    for box in sorted(boxes, key=lambda rect: rect.y0):
        active = [other for other in active if other.y1 > box.y0]
        for other in active:
            area = min(box.get_area(), other.get_area())
            if (box & other).get_area() > 0.3 * area:
                point = f"({box.x0:.1f}, {box.y0:.1f})"
                return [f"Review text overlap near {point} pt from PDF top left."]
        active.append(box)
    return []


def _inspect(
    pdf: pymupdf.Document, page: pymupdf.Page, scale: float
) -> dict[str, object]:
    errors = []
    fonts = []
    for xref, _, _, name, *_ in page.get_fonts():
        embedded = bool(xref and pdf.extract_font(xref)[3])
        fonts.append({"name": name, "embedded": embedded})
        if not embedded:
            errors.append(f"Embed font {name}.")
    spans = [
        span
        for span in page.get_texttrace()
        if span["type"] != 3
        and span["opacity"] > 0
        and any(not chr(char[0]).isspace() for char in span["chars"])
    ]
    sizes = [span["size"] * scale for span in spans]
    widths = [
        path["width"] * scale
        for path in page.get_drawings()
        if "s" in path["type"] and path["stroke_opacity"] > 0
    ]
    if not sizes or not fonts:
        errors.append("No inspectable text. Export live text with embedded fonts.")
    if sizes and min(sizes) < 9 - 1e-5:
        errors.append(f"Smallest text {min(sizes):.4g} pt. Increase to at least 9 pt.")
    if widths and min(widths) < 0.25 - 1e-5:
        errors.append(
            f"Thinnest stroke {min(widths):.4g} pt. Increase to at least 0.25 pt."
        )
    # MuPDF pads text ink bounds by one point. Work in unrotated PDF coordinates.
    bounds = page.rect * page.derotation_matrix
    bounds += (-1.01, -1.01, 1.01, 1.01)
    boxes = [pymupdf.Rect(span["bbox"]) for span in spans]
    for kind, ink in page.get_bboxlog():
        if kind in {"fill-text", "stroke-text"} and not bounds.contains(
            pymupdf.Rect(ink)
        ):
            errors.append(
                f"Text clipped at page edge. Check PDF ink bounds {ink} (pt)."
            )
    return {
        "scale": scale,
        "min_font_pt": min(sizes, default=None),
        "min_stroke_pt": min(widths, default=None),
        "fonts": fonts,
        "errors": errors,
        "warnings": _overlap_warnings(boxes),
    }


def main() -> int:
    """Return 1 for print failures and 2 for invalid input or output."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument(
        "--width-mm", type=float, required=True, help="Placed figure width in mm"
    )
    parser.add_argument("--out", type=Path, required=True, help="Proof directory")
    args = parser.parse_args()
    try:
        with pymupdf.open(args.source) as document:
            if document.needs_pass or len(document) != 1:
                parser.error("expected one page without password protection")
            if not document.is_pdf:
                with args.source.open("rb") as handle:
                    if handle.read(8) != b"\x89PNG\r\n\x1a\n":
                        parser.error("expected a PDF or PNG")
                if args.source.resolve().parent == args.out.resolve():
                    parser.error("use a separate directory for PNG proofs")
            page = document[0]
            scale = args.width_mm * 72 / 25.4 / page.rect.width
            width = args.width_mm * DPI / 25.4
            height = page.rect.height * scale * DPI / 72
            if not (
                1 <= width <= 10000
                and 1 <= height <= 10000
                and width * height <= 16000000
            ):
                parser.error(
                    "proof must fit 1-10000 px per side and 16 megapixels at 300 dpi"
                )
            if document.is_pdf:
                report = _inspect(document, page, scale)
            else:
                report = {
                    "errors": [],
                    "warnings": ["PNG color proof only. PDF checks are unavailable."],
                }
            report["width_mm"] = args.width_mm
            args.out.mkdir(parents=True, exist_ok=True)
            _write_proofs(page, scale, args.out)
            path = args.out / "report.json"
            path.write_text(
                json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
    except (OSError, RuntimeError, ValueError, pymupdf.FileDataError) as error:
        parser.error(str(error))
    print(path)
    return int(bool(report["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
