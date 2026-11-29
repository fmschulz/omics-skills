#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["jsonschema>=4.25.1"]
# ///
"""Apply interdomain HGT evidence gates with tree-decided direction polarization."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from jsonschema import ValidationError, validate

FORWARD_FIELDS = (
    "query_protein",
    "recipient_locus",
    "recipient_lineage",
    "recipient_domain",
    "identity",
    "query_coverage",
    "subject_coverage",
    "e_value",
    "bitscore",
)
ARBITER_FIELDS = (
    "entity_id",
    "entity_type",
    "hit_domain",
    "hit_lineage",
    "bitscore",
    "rank",
)
RECIPROCAL_FIELDS = ("query_protein", "recipient_locus", "forward_rank", "reverse_rank")
CONTEXT_FIELDS = (
    "recipient_locus",
    "recipient_contig",
    "recipient_domain_fraction",
    "donor_domain_fraction",
    "method",
)
TREE_FIELDS = (
    "candidate_id",
    "expected_clade",
    "nesting_clade",
    "support",
    "support_type",
    "shalrt",
    "tree_path",
)
DEPTH_FIELDS = ("lineage", "genomes_sampled")
HYPOTHESIS_FIELDS = (
    "hypothesis_id",
    "hypothesis",
    "type",
    "status",
    "evidence",
    "revision_stage",
)
REFLECTION_FIELDS = (
    "gate",
    "observed",
    "qc_status",
    "hypotheses_gained",
    "hypotheses_lost",
    "alternatives",
    "next_check",
    "literature_id",
)
REQUIRED_DOMAINS = frozenset(
    {"eukaryota", "bacteria", "archaea", "ncldv", "phage", "organelle"}
)
SUPPORT_TYPES = frozenset({"ufboot", "bootstrap", "sh_like"})
REQUIRED_GATES = ["database", "forward", "reciprocal", "context", "phylogeny", "final"]
Rows = list[dict[str, str]]
Lineage = tuple[str, ...]
SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "hgt-evidence.schema.json"


@dataclass(frozen=True, slots=True)
class TreeDecision:
    """Resolved phylogenetic direction and pass/reject outcome for one candidate."""

    direction: str
    phylogeny_pass: bool
    tree_disagrees: bool
    note: str


def digest(path: Path) -> str:
    """Compute hex SHA-256 of a file."""
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def lineage_of(text: str) -> Lineage:
    """Split a `;`-separated lineage into trimmed rank names."""
    return tuple(part.strip() for part in text.split(";") if part.strip())


def within(clade: Lineage, lineage: Lineage) -> bool:
    """Return whether `clade` is `lineage` itself or one of its ancestors."""
    return bool(clade) and lineage[: len(clade)] == clade


def read_tsv(path: Path, fields: tuple[str, ...]) -> Rows:
    """Read a non-empty TSV enforcing exact header and column count."""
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


def write_tsv(
    path: Path, fields: tuple[str, ...], rows: Sequence[dict[str, object]]
) -> None:
    """Write rows to a new TSV file."""
    with path.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=fields, delimiter="\t", lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


def is_percent(value: float) -> bool:
    """Return whether `value` is a finite number in 0..100."""
    return math.isfinite(value) and 0.0 <= value <= 100.0


def is_unit(value: float) -> bool:
    """Return whether `value` is a finite number in 0..1."""
    return math.isfinite(value) and 0.0 <= value <= 1.0


def _check_tree_row(row: dict[str, str]) -> None:
    cid = row["candidate_id"]
    support = float(row["support"])
    if not is_unit(support):
        raise ValueError(
            f"tree support for {cid} must be on a 0-1 scale, got {row['support']}"
        )
    stype = row["support_type"].strip()
    if stype not in SUPPORT_TYPES:
        raise ValueError(
            f"support_type for {cid} must be in {sorted(SUPPORT_TYPES)}, got {stype!r}"
        )
    raw_shalrt = row["shalrt"].strip().lower()
    if raw_shalrt != "na":
        shalrt = float(raw_shalrt)
        if not is_unit(shalrt):
            raise ValueError(
                f"shalrt for {cid} must be on 0-1 or 'na', got {row['shalrt']}"
            )


def check_inputs(
    args: argparse.Namespace, forward: Rows, arbiter: Rows, trees: Rows
) -> None:
    """Validate domain vocabulary, percent bounds, and 0-1 tree support values."""
    if args.min_identity is not None:
        if not is_percent(args.min_identity):
            raise ValueError(
                f"--min-identity must be a percent in 0..100, got {args.min_identity}"
            )
        for row in forward:
            if not is_percent(float(row["identity"])):
                raise ValueError(
                    f"identity for {row['query_protein']}/{row['recipient_locus']} "
                    f"must be a finite percent in 0..100, got {row['identity']}"
                )
    labels = [("--query-domain", args.query_domain)]
    labels.extend(("hit_domain", row["hit_domain"]) for row in arbiter)
    labels.extend(("recipient_domain", row["recipient_domain"]) for row in forward)
    for name, value in labels:
        if value not in REQUIRED_DOMAINS:
            raise ValueError(
                f"{name} {value!r} must be one of {', '.join(sorted(REQUIRED_DOMAINS))}"
            )
    for row in trees:
        _check_tree_row(row)


def load_databases(path: Path, *, verify_checksums: bool = False) -> dict[str, object]:
    """Validate database manifest schema, domain coverage, and file presence."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if (
        manifest.get("schema_version") != "1.0"
        or set(manifest.get("arbiter_domains", [])) != REQUIRED_DOMAINS
    ):
        raise ValueError(
            "database manifest must use schema 1.0 and cover all six arbiter domains"
        )
    for item in manifest.get("databases", []):
        target = Path(item.get("path", ""))
        target = target if target.is_absolute() else path.parent / target
        if not item.get("name") or not item.get("version") or not item.get("sha256"):
            raise ValueError("every database requires name, version, path, and sha256")
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError(f"database missing or empty: {item.get('name')}")
        if verify_checksums and digest(target) != item["sha256"]:
            raise ValueError(f"database checksum mismatch: {item.get('name')}")
        item["path"] = str(target.resolve())
    if len(manifest.get("databases", [])) < 3:
        raise ValueError(
            "arbiter, lineage_labels, and comparison_collection records are required"
        )
    return manifest


def _tree_supported(phy: dict[str, str]) -> bool:
    stype = phy["support_type"].strip()
    support = float(phy["support"])
    raw_shalrt = phy["shalrt"].strip().lower()
    shalrt_ok = raw_shalrt == "na" or float(raw_shalrt) >= 0.80
    if stype == "ufboot":
        return support >= 0.95 and shalrt_ok
    if stype == "bootstrap":
        return support >= 0.70 and shalrt_ok
    return False  # sh_like (VeryFastTree) is exploratory; requires ML confirmation


def matches_lineage(clade: Lineage, target: Lineage) -> bool:
    """Return whether `clade` is equal to, an ancestor of, or nested within `target`."""
    return within(clade, target) or within(target, clade)


def _resolve_tied_tree(
    *, in_recipient: bool, in_expected: bool, expected_differs: bool
) -> TreeDecision:
    if in_recipient and not (in_expected and expected_differs):
        return TreeDecision("recipient_to_query", True, False, "")
    if in_expected and expected_differs:
        return TreeDecision("query_to_recipient", True, False, "")
    return TreeDecision(
        "ambiguous", False, False, "tied arbiter domains and uninformative tree"
    )


def _evaluate_tree(
    hit_direction: str,
    recipient_lineage: str,
    phy: dict[str, str],
    *,
    hit_tie: bool,
) -> TreeDecision:
    """Resolve tree nesting against recipient/expected lineage and hit direction."""
    if not _tree_supported(phy):
        reason = (
            "exploratory sh_like tree requires ML confirmation"
            if phy["support_type"].strip() == "sh_like"
            else "tree support below ML threshold"
        )
        return TreeDecision(hit_direction, False, False, reason)

    nesting = lineage_of(phy["nesting_clade"])
    recipient = lineage_of(recipient_lineage)
    expected = lineage_of(phy["expected_clade"])
    expected_differs = expected != recipient
    shared_ancestor = (
        expected_differs and within(nesting, recipient) and within(nesting, expected)
    )
    if shared_ancestor:
        return TreeDecision(
            "ambiguous" if hit_tie else hit_direction,
            False,
            False,
            "nesting clade is an ancestor of both lineages",
        )

    in_recipient = matches_lineage(nesting, recipient)
    in_expected = matches_lineage(nesting, expected)

    if hit_tie:
        return _resolve_tied_tree(
            in_recipient=in_recipient,
            in_expected=in_expected,
            expected_differs=expected_differs,
        )

    if hit_direction == "recipient_to_query":
        ok = in_recipient
        note = "" if ok else "supported tree disagrees with recipient_to_query"
        return TreeDecision("recipient_to_query", ok, not ok, note)

    if hit_direction == "query_to_recipient":
        ok = in_expected and not in_recipient
        note = "" if ok else "supported tree disagrees with query_to_recipient"
        return TreeDecision("query_to_recipient", ok, not ok, note)

    return TreeDecision("ambiguous", False, False, "")


def _score_candidate(
    hit: dict[str, str],
    best: dict[str, dict[str, str]],
    rbh: dict[tuple[str, str], bool],
    context: dict[str, dict[str, str]],
    tree: dict[str, dict[str, str]],
    args: argparse.Namespace,
) -> dict[str, object]:
    query_id, locus = hit["query_protein"], hit["recipient_locus"]
    if (
        query_id not in best
        or locus not in best
        or locus not in context
        or query_id not in tree
    ):
        raise ValueError(
            f"candidate lacks arbiter, context, or tree evidence: {query_id}/{locus}"
        )
    q_domain, r_domain = best[query_id]["hit_domain"], best[locus]["hit_domain"]
    recipient_domain = hit["recipient_domain"]
    supports_r2q = q_domain == recipient_domain
    supports_q2r = r_domain == args.query_domain
    hit_tie = supports_r2q and supports_q2r

    reasons: list[str] = []
    if hit_tie:
        hit_dir = "ambiguous"
    elif supports_r2q:
        hit_dir = "recipient_to_query"
    elif supports_q2r:
        hit_dir = "query_to_recipient"
    else:
        hit_dir = "ambiguous"
        reasons.append(
            f"query best arbiter domain {q_domain} differs from recipient "
            f"domain {recipient_domain}, and recipient best arbiter domain "
            f"{r_domain} is not --query-domain {args.query_domain}"
        )

    decision = _evaluate_tree(
        hit_dir, hit["recipient_lineage"], tree[query_id], hit_tie=hit_tie
    )
    direction = decision.direction
    if decision.note and direction == "ambiguous":
        reasons.append(decision.note)

    if args.min_identity is not None and float(hit["identity"]) < args.min_identity:
        direction = "ambiguous"
        reasons.append(
            f"identity {hit['identity']} is below --min-identity {args.min_identity:g}"
        )

    ctx = context[locus]
    frame_aware = recipient_domain != "eukaryota" or ctx["method"] == "diamond_blastx"
    context_pass = float(ctx["recipient_domain_fraction"]) >= 0.6 and frame_aware
    homology_pass = (
        float(hit["query_coverage"]) >= 0.5
        and float(hit["subject_coverage"]) >= 0.5
        and float(hit["e_value"]) <= 1e-5
    )
    reciprocal_pass = rbh.get((query_id, locus), False)

    if not homology_pass or decision.tree_disagrees:
        status = "rejected"
    elif (
        all((homology_pass, reciprocal_pass, context_pass, decision.phylogeny_pass))
        and direction != "ambiguous"
    ):
        status = "confirmed"
    else:
        status = "candidate"

    return {
        **hit,
        "query_best_domain": q_domain,
        "recipient_best_domain": r_domain,
        "reciprocal_best_hit": str(reciprocal_pass).lower(),
        "direction": direction,
        "context_pass": str(context_pass).lower(),
        "frame_aware_context": str(frame_aware).lower(),
        "phylogeny_support": tree[query_id]["support"],
        "phylogeny_pass": str(decision.phylogeny_pass).lower(),
        "status": status,
        "ambiguity_reason": "; ".join(reasons),
    }


def _run_pipeline(args: argparse.Namespace) -> Path:
    forward = read_tsv(args.forward_hits, FORWARD_FIELDS)
    arbiter = read_tsv(args.arbiter_hits, ARBITER_FIELDS)
    reciprocal = read_tsv(args.reciprocal, RECIPROCAL_FIELDS)
    contexts = read_tsv(args.context, CONTEXT_FIELDS)
    trees = read_tsv(args.trees, TREE_FIELDS)
    depths = read_tsv(args.sampling_depth, DEPTH_FIELDS)
    hypotheses = read_tsv(args.hypotheses, HYPOTHESIS_FIELDS)
    reflections = read_tsv(args.reflections, REFLECTION_FIELDS)
    databases = load_databases(args.databases, verify_checksums=args.verify_checksums)
    unique_ids = {row["hypothesis_id"] for row in hypotheses}
    if len(unique_ids) != len(hypotheses):
        raise ValueError("hypothesis_id values must be unique")
    if len(unique_ids) < 5 or not any(
        row["type"] in {"technical", "null"} for row in hypotheses
    ):
        raise ValueError(
            "at least five distinct hypotheses with a technical/null row are required"
        )
    if [row["gate"] for row in reflections] != REQUIRED_GATES:
        raise ValueError(
            f"reflections must cover gates in order: {', '.join(REQUIRED_GATES)}"
        )
    check_inputs(args, forward, arbiter, trees)

    best: dict[str, dict[str, str]] = {}
    for row in arbiter:
        if int(row["rank"]) == 1:
            if row["entity_id"] in best:
                raise ValueError(f"multiple rank-1 arbiter hits for {row['entity_id']}")
            best[row["entity_id"]] = row
    rbh = {
        (row["query_protein"], row["recipient_locus"]): (
            int(row["forward_rank"]) == 1 and int(row["reverse_rank"]) == 1
        )
        for row in reciprocal
    }
    context = {row["recipient_locus"]: row for row in contexts}
    tree = {row["candidate_id"]: row for row in trees}
    candidates = [
        _score_candidate(hit, best, rbh, context, tree, args) for hit in forward
    ]

    confirmed = Counter(
        str(row["recipient_lineage"])
        for row in candidates
        if row["status"] == "confirmed"
    )
    depth_map = {row["lineage"]: int(row["genomes_sampled"]) for row in depths}
    normalization: list[dict[str, object]] = []
    for lineage in sorted(set(depth_map) | set(confirmed)):
        depth = depth_map.get(lineage, 0)
        if depth <= 0:
            raise ValueError(f"missing positive sampling depth for lineage: {lineage}")
        normalization.append(
            {
                "lineage": lineage,
                "confirmed_candidates": confirmed[lineage],
                "genomes_sampled": depth,
                "candidates_per_100_genomes": f"{100 * confirmed[lineage] / depth:.6f}",
            }
        )

    manifest = {
        "schema_version": "1.0",
        "query_domain": args.query_domain,
        "min_identity": args.min_identity,
        "databases": databases,
        "candidate_count": len(candidates),
        "confirmed_count": sum(row["status"] == "confirmed" for row in candidates),
        "gates": REQUIRED_GATES,
    }
    validate(manifest, json.loads(SCHEMA.read_text(encoding="utf-8")))
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError(f"output directory is not empty: {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)

    candidate_fields = (
        *FORWARD_FIELDS,
        "query_best_domain",
        "recipient_best_domain",
        "reciprocal_best_hit",
        "direction",
        "context_pass",
        "frame_aware_context",
        "phylogeny_support",
        "phylogeny_pass",
        "status",
        "ambiguity_reason",
    )
    write_tsv(args.out / "hgt_candidates.tsv", candidate_fields, candidates)
    origin_rows: list[dict[str, object]] = [
        {
            "query_protein": row["query_protein"],
            "best_domain": best[row["query_protein"]]["hit_domain"],
            "best_lineage": best[row["query_protein"]]["hit_lineage"],
            "origin_class": "query_core"
            if best[row["query_protein"]]["hit_domain"] == args.query_domain
            else "donor_derived",
        }
        for row in forward
    ]
    write_tsv(
        args.out / "query_protein_origin.tsv",
        ("query_protein", "best_domain", "best_lineage", "origin_class"),
        origin_rows,
    )
    write_tsv(
        args.out / "lineage_sampling_normalization.tsv",
        (
            "lineage",
            "confirmed_candidates",
            "genomes_sampled",
            "candidates_per_100_genomes",
        ),
        normalization,
    )
    write_tsv(args.out / "phylogeny_evidence.tsv", TREE_FIELDS, trees)
    write_tsv(args.out / "hypothesis_register.tsv", HYPOTHESIS_FIELDS, hypotheses)
    write_tsv(args.out / "gate_reflections.tsv", REFLECTION_FIELDS, reflections)
    (args.out / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return args.out.resolve()


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forward_hits", type=Path)
    parser.add_argument("--arbiter-hits", type=Path, required=True)
    parser.add_argument("--reciprocal", type=Path, required=True)
    parser.add_argument("--context", type=Path, required=True)
    parser.add_argument("--trees", type=Path, required=True)
    parser.add_argument("--sampling-depth", type=Path, required=True)
    parser.add_argument("--databases", type=Path, required=True)
    parser.add_argument("--hypotheses", type=Path, required=True)
    parser.add_argument("--reflections", type=Path, required=True)
    parser.add_argument("--query-domain", required=True)
    parser.add_argument(
        "--min-identity",
        type=float,
        default=None,
        help="percent identity below which direction is ambiguous (default: off)",
    )
    parser.add_argument(
        "--verify-checksums",
        action="store_true",
        help="recompute SHA-256 checksums for database files listed in databases.json",
    )
    parser.add_argument("--out", type=Path, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run HGT evidence gating and emit a single JSON envelope."""
    args = build_parser().parse_args(argv)
    try:
        out = _run_pipeline(args)
        envelope = {
            "ok": True,
            "skill": "bio-interdomain-hgt",
            "out": str(out),
            "manifest": str(out / "run_manifest.json"),
            "warnings": [],
        }
        print(json.dumps(envelope))
    except (OSError, ValueError, json.JSONDecodeError, ValidationError) as error:
        err_env = {
            "ok": False,
            "skill": "bio-interdomain-hgt",
            "error": {"code": type(error).__name__, "message": str(error)},
        }
        print(json.dumps(err_env))
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
