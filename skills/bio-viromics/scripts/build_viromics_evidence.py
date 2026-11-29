#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4.25.1"]
# ///
"""Validate branch-scoped viromics resources and assemble comparative evidence."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from jsonschema import ValidationError, validate

METRIC_FIELDS = (
    "genome",
    "role",
    "group",
    "genome_size",
    "gene_count",
    "literature_min",
    "literature_max",
    "literature_doi",
)
HYPOTHESIS_FIELDS = (
    "hypothesis_id",
    "hypothesis",
    "type",
    "status",
    "evidence",
    "revision_stage",
)
REFLECTION_FIELDS = (
    "stage",
    "observed",
    "qc_status",
    "hypotheses_gained",
    "hypotheses_lost",
    "alternatives",
    "next_check",
    "literature_id",
)
BRANCH_TOOLS: Mapping[str, frozenset[str]] = {
    "giant_virus": frozenset({"gvclass"}),
    "phage": frozenset({"genomad", "checkv", "vcontact3"}),
    "endogenized": frozenset({"virosync"}),
    "other": frozenset({"genomad", "checkv"}),
}
COMPARATIVE = {
    "marker_census.tsv": ("genome", "category", "family_id", "copy_number"),
    "family_copy_number_comparison.tsv": (
        "family_id",
        "query_copy_number",
        "relative_median",
        "status",
    ),
    "conserved_neighborhoods.tsv": ("query_block_id", "relative", "members"),
    "ncRNA_census.tsv": ("assembly", "class", "model", "count"),
}
SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "evidence-bundle.schema.json"


def sha256(path: Path) -> str:
    """Compute hex SHA-256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree_sha256(path: Path) -> str:
    """Compute deterministic hex SHA-256 over all files in a directory."""
    digest = hashlib.sha256()
    files = sorted(item for item in path.rglob("*") if item.is_file())
    if not files:
        raise ValueError(f"database directory has no files: {path}")
    for item in files:
        digest.update(item.relative_to(path).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(sha256(item).encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def read_tsv(path: Path, fields: tuple[str, ...]) -> list[dict[str, str]]:
    """Read a non-empty TSV and enforce exact header and column count."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != fields:
            raise ValueError(f"{path}: columns must be exactly {', '.join(fields)}")
        rows = []
        for number, row in enumerate(reader, start=1):
            if None in row or None in row.values():
                raise ValueError(
                    f"{path}: data row {number} must have exactly {len(fields)} fields"
                )
            rows.append(row)
    if not rows:
        raise ValueError(f"{path}: no rows")
    return rows


def check_comparative(directory: Path) -> None:
    """Require each comparative table to exist and carry its minimum columns."""
    for name, required in COMPARATIVE.items():
        path = directory / name
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(
                f"required comparative artifact is missing or empty: {path}"
            )
        with path.open(newline="", encoding="utf-8") as handle:
            header = next(csv.reader(handle, delimiter="\t"), [])
        missing = [column for column in required if column not in header]
        if missing:
            raise ValueError(f"{path}: missing required columns {', '.join(missing)}")


def _required_keys(branches: Sequence[str]) -> set[str]:
    if not branches:
        raise ValueError("branches must list at least one branch")
    unknown = [branch for branch in branches if branch not in BRANCH_TOOLS]
    if unknown:
        raise ValueError(
            f"unknown viromics branch(es): {', '.join(unknown)}; "
            f"expected {', '.join(sorted(BRANCH_TOOLS))}"
        )
    keys: set[str] = set()
    for branch in branches:
        for tool in BRANCH_TOOLS[branch]:
            keys.add(tool)
            keys.add(f"{tool}_db")
    return keys


def _validate_database_item(
    name: str, item: dict[str, object], base_dir: Path, *, verify_checksums: bool
) -> None:
    db = Path(str(item.get("path", "")))
    db = db if db.is_absolute() else base_dir / db
    kind = str(item.get("kind", "file"))
    if kind == "file":
        if not db.is_file() or db.stat().st_size == 0:
            raise ValueError(f"database resource file is missing or empty: {db}")
        if verify_checksums and sha256(db) != item["sha256"]:
            raise ValueError(f"database checksum mismatch for {name}")
    elif kind == "directory":
        if not db.is_dir() or not any(p.is_file() for p in db.rglob("*")):
            raise ValueError(f"database resource directory is missing or empty: {db}")
        if verify_checksums and tree_sha256(db) != item["sha256"]:
            raise ValueError(f"database checksum mismatch for {name}")
    else:
        raise ValueError(f"database resource kind must be file or directory: {name}")
    item["path"] = str(db.resolve())
    item["kind"] = kind


def load_resources(
    path: Path, *, verify_checksums: bool = False
) -> tuple[list[str], dict[str, object]]:
    """Validate `resources.json` for declared branches and verify DB paths."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != "1.0" or not isinstance(
        data.get("resources"), dict
    ):
        raise ValueError("resource manifest must use schema 1.0 with a resources map")
    raw_branches = data.get("branches")
    if not isinstance(raw_branches, list) or not raw_branches:
        raise ValueError(
            "resource manifest must declare a non-empty `branches` list "
            "(e.g. ['giant_virus'], ['phage'], ['endogenized'], or ['other'])"
        )
    branches = list(raw_branches)
    required = _required_keys(branches)
    resources: dict[str, object] = data["resources"]
    missing = sorted(required - set(resources))
    if missing:
        raise ValueError(
            f"resource manifest for {branches} is missing: {', '.join(missing)}"
        )
    for name, item in resources.items():
        if (
            not isinstance(item, dict)
            or not item.get("version")
            or not item.get("sha256")
        ):
            raise ValueError(f"resource {name} requires version and sha256")
        if name.endswith("_db"):
            _validate_database_item(
                name, item, path.parent, verify_checksums=verify_checksums
            )
    return branches, resources


def compute_frontier(metrics: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    """Compare each query genome size against at least two same-group references."""
    by_group: dict[str, list[int]] = {}
    for row in metrics:
        if row["role"] == "reference":
            by_group.setdefault(row["group"], []).append(int(row["genome_size"]))
    frontier: list[dict[str, str]] = []
    for row in metrics:
        if row["role"] != "query":
            continue
        baseline = sorted(by_group.get(row["group"], []))
        if len(baseline) < 2:
            raise ValueError(
                f"query {row['genome']} requires at least two same-group references"
            )
        size = int(row["genome_size"])
        percentile = 100 * sum(value <= size for value in baseline) / len(baseline)
        mid = len(baseline)
        median = (baseline[(mid - 1) // 2] + baseline[mid // 2]) / 2
        lit_min, lit_max = int(row["literature_min"]), int(row["literature_max"])
        if size > lit_max:
            record_class = "above_literature_max"
        elif size < lit_min:
            record_class = "below_literature_min"
        else:
            record_class = "within_known_range"
        frontier.append(
            {
                **row,
                "relative_percentile": f"{percentile:.1f}",
                "relative_median": f"{median:g}",
                "distance_from_median": f"{size - median:g}",
                "record_class": record_class,
            }
        )
    return frontier


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("--resources", type=Path, required=True)
    parser.add_argument("--hypotheses", type=Path, required=True)
    parser.add_argument("--reflections", type=Path, required=True)
    parser.add_argument("--comparative-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--verify-checksums",
        action="store_true",
        help="recompute SHA-256 checksums for every database file or directory",
    )
    return parser


def _build_bundle(args: argparse.Namespace) -> Path:
    metrics = read_tsv(args.metrics, METRIC_FIELDS)
    hypotheses = read_tsv(args.hypotheses, HYPOTHESIS_FIELDS)
    reflections = read_tsv(args.reflections, REFLECTION_FIELDS)
    branches, resources = load_resources(
        args.resources, verify_checksums=args.verify_checksums
    )
    unique_ids = {row["hypothesis_id"] for row in hypotheses}
    if len(unique_ids) != len(hypotheses):
        raise ValueError("hypothesis_id values must be unique")
    if len(unique_ids) < 5:
        raise ValueError("at least five distinct hypotheses are required")
    if not any(row["type"] in {"technical", "null"} for row in hypotheses):
        raise ValueError(
            "hypothesis register requires at least one technical or null row"
        )
    stages = [row["stage"] for row in reflections]
    if stages[:1] != ["initial"] or "final" not in stages or len(stages) < 2:
        raise ValueError(
            "reflections must start at initial, include final, and have >= 2 rows"
        )
    valid_qc = {"passed", "failed", "conditional"}
    if any(row["qc_status"] not in valid_qc for row in reflections):
        raise ValueError("reflection qc_status must be passed, failed, or conditional")
    check_comparative(args.comparative_dir)
    frontier = compute_frontier(metrics)
    fields = (
        *METRIC_FIELDS,
        "relative_percentile",
        "relative_median",
        "distance_from_median",
        "record_class",
    )
    manifest = {
        "schema_version": "1.0",
        "branches": branches,
        "resources": resources,
        "hypothesis_count": len(hypotheses),
        "reflection_stages": stages,
        "comparative_artifacts": list(COMPARATIVE),
    }
    validate(manifest, json.loads(SCHEMA.read_text(encoding="utf-8")))
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError(f"output directory is not empty: {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)
    for name in COMPARATIVE:
        shutil.copyfile(args.comparative_dir / name, args.out / name)
    shutil.copyfile(args.hypotheses, args.out / "hypothesis_register.tsv")
    shutil.copyfile(args.reflections, args.out / "intermediate_reflections.tsv")
    with (args.out / "genome_size_frontier.tsv").open(
        "x", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(frontier)
    (args.out / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return args.out.resolve()


def main(argv: Sequence[str] | None = None) -> int:
    """Validate inputs, write viromics evidence bundle, and emit JSON envelope."""
    args = build_parser().parse_args(argv)
    try:
        out = _build_bundle(args)
        envelope = {
            "ok": True,
            "skill": "bio-viromics",
            "out": str(out),
            "manifest": str(out / "run_manifest.json"),
            "warnings": [],
        }
        print(json.dumps(envelope))
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as error:
        err_env = {
            "ok": False,
            "skill": "bio-viromics",
            "error": {"code": type(error).__name__, "message": str(error)},
        }
        print(json.dumps(err_env))
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
