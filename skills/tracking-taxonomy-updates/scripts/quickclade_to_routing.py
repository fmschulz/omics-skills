#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Normalize QuickClade 40.05 output and Tiara/geNomad hits into domain_routing.tsv.

Reads `format=machine` output from BBTools 40.05 (21 columns) or 39.85 (26 columns)
by column header, keeps the best hit (first row) per query, and filters claims by
calibrated length (`--min-length`, default 3000 bp) and 3-mer distance (`--max-k3dif`,
default 0.055; skipped with `--per-bin`). QuickClade's `Confidence` column is recorded
for provenance only and is never used as a filter. Optional `--tiara` and `--genomad`
tables merge eukaryotic and viral evidence and flag cross-domain conflicts.
"""

from __future__ import annotations

import argparse
import csv
import fcntl
import math
import os
import re
import sys
import tempfile
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MIN_LENGTH = 3000
DEFAULT_MAX_K3DIF = 0.055
QUERY_COLUMN = "#QueryName"
REQUIRED_COLUMNS = (
    QUERY_COLUMN,
    "Q_Bases",
    "Q_Contigs",
    "k3dif",
    "lineage",
    "Confidence",
)
DOMAIN_PREFIXES = ("sk__", "d__")
GIANT_VIRUS_PHYLA = ("Nucleocytoviricota", "Mirusviricota", "Preplasmiviricota")
RANK_PREFIX = re.compile(r"^[a-z]{1,3}__")
TIARA_EUKARYOTE = frozenset({"eukarya", "organelle", "mitochondrion", "plastid"})
TIARA_PROKARYOTE = frozenset({"bacteria", "archaea", "prokarya"})

OUTPUT_FIELDS = (
    "sample_id",
    "query_id",
    "contig_id",
    "quickclade_domain",
    "quickclade_taxonomy",
    "quickclade_confidence",
    "contig_bases",
    "k3dif",
    "quickclade_filter",
    "evidence_sources",
    "route",
    "downstream_tool",
    "review_flag",
    "notes",
)


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Calibrated cutoffs deciding whether a QuickClade hit makes a domain claim."""

    min_length: int = DEFAULT_MIN_LENGTH
    max_k3dif: float = DEFAULT_MAX_K3DIF

    def __post_init__(self) -> None:
        if self.min_length < 0:
            raise ValueError(f"--min-length must be >= 0, got {self.min_length}")
        if not math.isfinite(self.max_k3dif) or not 0.0 <= self.max_k3dif <= 1.0:
            raise ValueError(
                f"--max-k3dif must be a finite number from 0 to 1, got {self.max_k3dif}"
            )


@dataclass(frozen=True, slots=True)
class ConvertOptions:
    """Options controlling QuickClade filtering and multi-line evidence merging."""

    thresholds: Thresholds = Thresholds()
    per_bin: bool = False
    tiara_path: Path | None = None
    genomad_path: Path | None = None
    append: bool = False


@dataclass(frozen=True, slots=True)
class ViralEvidence:
    """One geNomad viral call for a contig."""

    taxonomy: str
    is_provirus: bool
    giant_virus_phylum: str


@dataclass(frozen=True, slots=True)
class RouteState:
    """Current routing decision accumulated across triage evidence lines."""

    route: str
    tool: str
    review: str
    sources: tuple[str, ...]
    notes: tuple[str, ...]


DEFAULT_OPTIONS = ConvertOptions()


def giant_virus_phylum(lineage: str) -> str:
    """Return a giant-virus phylum present in a `;`-separated lineage, or ''."""
    names = {RANK_PREFIX.sub("", rank.strip()) for rank in lineage.split(";")}
    return next((phylum for phylum in GIANT_VIRUS_PHYLA if phylum in names), "")


def domain_of(lineage: str) -> str:
    """Return the lineage domain, or giant-virus phylum, or '' when absent."""
    if phylum := giant_virus_phylum(lineage):
        return phylum
    ranks = lineage.split(";")
    for prefix in DOMAIN_PREFIXES:
        if ranks[0].startswith(prefix):
            return ranks[0].removeprefix(prefix)
    return ""


def route(domain: str) -> tuple[str, str, str, str]:
    """Map a domain label to `(route, downstream_tool, review_flag, notes)`."""
    value = domain.strip().lower()
    gv_tags = ("nucleocyt", "mirusvir", "preplasmiv", "giant", "ncldv")
    if any(tag in value for tag in gv_tags):
        return "giant_virus", "gvclass", "false", "validate with marker-gene phylogeny"
    if "viral" in value or "virus" in value or "phage" in value:
        return (
            "prokaryotic_virus",
            "vcontact3",
            "false",
            "confirm lineage before clustering",
        )
    if "bacter" in value or "archaea" in value:
        return "prokaryote", "gtdbtk", "false", ""
    if "euk" in value or "fung" in value:
        return "eukaryote", "eukcc", "false", ""
    return "manual_review", "", "true", "mixed, uncalibrated, or unknown domain"


def claim_filter(
    bases: int,
    domain: str,
    k3dif: float,
    thresholds: Thresholds,
    *,
    per_bin: bool = False,
) -> str:
    """Classify a QuickClade hit as `pass`, `short`, `no_domain`, or `distant`."""
    if bases < thresholds.min_length:
        return "short"
    if not domain:
        return "no_domain"
    if not per_bin and k3dif > thresholds.max_k3dif:
        return "distant"
    return "pass"


def best_hits(rows: Iterable[dict[str, str]]) -> Iterator[dict[str, str]]:
    """Yield the first row of each contiguous run sharing a query name."""
    previous = None
    for row in rows:
        if row[QUERY_COLUMN] != previous:
            yield row
        previous = row[QUERY_COLUMN]


def load_tiara(path: Path) -> dict[str, str]:
    """Read Tiara TSV output and return `{contig_id: normalized_class}`."""
    rows = read_rows(path, expected=("sequence_id", "class_fst_stage"))
    calls: dict[str, str] = {}
    for row in rows:
        contig = row["sequence_id"].strip().split()[0]
        first = row["class_fst_stage"].strip().lower()
        second = row.get("class_snd_stage", "").strip().lower()
        calls[contig] = second if second and second not in {"unknown", "n/a"} else first
    return calls


def load_genomad(path: Path) -> dict[str, ViralEvidence]:
    """Read geNomad `<prefix>_virus_summary.tsv` into `{contig_id: ViralEvidence}`."""
    rows = read_rows(path, expected=("seq_name", "taxonomy"))
    calls: dict[str, ViralEvidence] = {}
    for row in rows:
        raw_name = row["seq_name"].strip().split()[0]
        contig = raw_name.split("|provirus_", 1)[0]
        topology = row.get("topology", "").strip().lower()
        is_provirus = "provirus" in topology or "|provirus_" in raw_name
        taxonomy = row["taxonomy"].strip()
        gv = giant_virus_phylum(taxonomy)
        existing = calls.get(contig)
        should_replace = (
            existing is None
            or (existing.is_provirus and not is_provirus)
            or (bool(gv) and not existing.giant_virus_phylum)
        )
        if should_replace:
            calls[contig] = ViralEvidence(
                taxonomy=taxonomy, is_provirus=is_provirus, giant_virus_phylum=gv
            )
    return calls


def _apply_tiara(state: RouteState, tiara_call: str | None) -> RouteState:
    if not tiara_call or (
        tiara_call not in TIARA_EUKARYOTE and tiara_call not in TIARA_PROKARYOTE
    ):
        return state
    sources = (*state.sources, "tiara")
    if tiara_call in TIARA_EUKARYOTE:
        if state.route == "prokaryote":
            conflict = f"conflict: quickclade=prokaryote vs tiara={tiara_call}"
            return RouteState(
                "manual_review", "", "true", sources, (*state.notes, conflict)
            )
        if state.route in {"manual_review", "eukaryote"}:
            return RouteState(
                "eukaryote",
                "eukcc",
                "false",
                sources,
                (*state.notes, f"tiara={tiara_call}"),
            )
    elif state.route == "eukaryote":
        conflict = f"conflict: quickclade=eukaryote vs tiara={tiara_call}"
        return RouteState(
            "manual_review", "", "true", sources, (*state.notes, conflict)
        )
    return RouteState(state.route, state.tool, state.review, sources, state.notes)


def _apply_genomad(state: RouteState, viral: ViralEvidence | None) -> RouteState:
    if viral is None:
        return state
    sources = (*state.sources, "genomad")
    if viral.is_provirus:
        return RouteState(
            state.route,
            state.tool,
            state.review,
            sources,
            (*state.notes, "provirus_excise_for_viromics"),
        )
    has_conflict = any(note.startswith("conflict:") for note in state.notes)
    if has_conflict:
        tag = (
            f"genomad={viral.giant_virus_phylum}"
            if viral.giant_virus_phylum
            else "genomad_virus"
        )
        return RouteState("manual_review", "", "true", sources, (*state.notes, tag))
    if viral.giant_virus_phylum:
        note = f"genomad={viral.giant_virus_phylum}"
        return RouteState(
            "giant_virus", "gvclass", "false", sources, (*state.notes, note)
        )
    cellular_consensus = (
        state.route in {"prokaryote", "eukaryote"}
        and "tiara" in state.sources
        and "quickclade" in state.sources
    )
    if cellular_consensus:
        conflict = "conflict: cellular_consensus vs genomad_virus"
        return RouteState(
            "manual_review", "", "true", sources, (*state.notes, conflict)
        )
    return RouteState(
        "prokaryotic_virus",
        "vcontact3",
        "false",
        sources,
        (*state.notes, "genomad_virus"),
    )


def _resolve_evidence(
    qc_filter: str,
    qc_domain: str,
    tiara_call: str | None,
    viral_call: ViralEvidence | None,
) -> RouteState:
    if qc_filter == "pass":
        route_name, tool, review, note = route(qc_domain)
        notes = (note,) if note else ()
        state = RouteState(route_name, tool, review, ("quickclade",), notes)
    else:
        state = RouteState(
            "manual_review", "", "true", (), (f"quickclade_filter={qc_filter}",)
        )
    state = _apply_tiara(state, tiara_call)
    return _apply_genomad(state, viral_call)


def routing_row(
    hit: dict[str, str],
    sample_id: str,
    thresholds: Thresholds,
    *,
    per_bin: bool = False,
    tiara: Mapping[str, str] | None = None,
    genomad: Mapping[str, ViralEvidence] | None = None,
) -> dict[str, str]:
    """Build one routing row from a QuickClade hit and optional Tiara/geNomad tables."""
    query = hit[QUERY_COLUMN].strip()
    if not per_bin and hit["Q_Contigs"].strip() != "1":
        raise ValueError(
            f"query {query!r} spans {hit['Q_Contigs']} contigs; "
            "run QuickClade with percontig, or pass --per-bin for bins"
        )
    bases = _parse_int(hit["Q_Bases"], "Q_Bases", query)
    k3dif = _parse_distance(hit["k3dif"], "k3dif", query)
    domain = domain_of(hit["lineage"])
    qc_filter = claim_filter(bases, domain, k3dif, thresholds, per_bin=per_bin)
    contig_id = query.split()[0]
    decision = _resolve_evidence(
        qc_filter,
        domain,
        tiara.get(contig_id) if tiara else None,
        genomad.get(contig_id) if genomad else None,
    )
    return {
        "sample_id": sample_id,
        "query_id": query,
        "contig_id": contig_id,
        "quickclade_domain": domain,
        "quickclade_taxonomy": hit["lineage"].strip(),
        "quickclade_confidence": hit["Confidence"].strip(),
        "contig_bases": str(bases),
        "k3dif": f"{k3dif:g}",
        "quickclade_filter": qc_filter,
        "evidence_sources": "+".join(decision.sources) or "none",
        "route": decision.route,
        "downstream_tool": decision.tool,
        "review_flag": decision.review,
        "notes": "; ".join(decision.notes),
    }


def _parse_int(raw: str, field: str, query: str) -> int:
    value = int(raw.strip())
    if value < 0:
        raise ValueError(f"{field} for {query!r} must be >= 0, got {raw!r}")
    return value


def _parse_distance(raw: str, field: str, query: str) -> float:
    value = float(raw.strip())
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(
            f"{field} for {query!r} must be a finite number >= 0, got {raw!r}"
        )
    return value


def read_rows(path: Path, *, expected: tuple[str, ...]) -> list[dict[str, str]]:
    """Read a TSV and fail when any expected column is missing."""
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        columns = reader.fieldnames or []
        missing = [name for name in expected if name not in columns]
        if missing:
            raise ValueError(f"{path} lacks the columns {missing}; found {columns}")
        return list(reader)


def read_routing_table(path: Path) -> list[dict[str, str]]:
    """Read an existing routing table whose header matches `OUTPUT_FIELDS` exactly."""
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if tuple(reader.fieldnames or ()) != OUTPUT_FIELDS:
            raise ValueError(
                f"cannot append to {path}: its header is {reader.fieldnames}, "
                f"expected exactly {list(OUTPUT_FIELDS)}"
            )
        return list(reader)


def convert(
    source: Path,
    output: Path,
    sample_id: str,
    *,
    options: ConvertOptions = DEFAULT_OPTIONS,
) -> int:
    """Write one routing row per query; `options.append` adds rows under a lock."""
    rows = read_rows(source, expected=REQUIRED_COLUMNS)
    if not rows:
        raise ValueError("QuickClade table has no data rows")
    tiara = load_tiara(options.tiara_path) if options.tiara_path else None
    genomad = load_genomad(options.genomad_path) if options.genomad_path else None
    new_rows = [
        routing_row(
            hit,
            sample_id,
            options.thresholds,
            per_bin=options.per_bin,
            tiara=tiara,
            genomad=genomad,
        )
        for hit in best_hits(rows)
    ]
    with locked(output):
        if output.exists() and not options.append:
            raise ValueError(
                f"refusing to overwrite {output}; pass --append to add a sample"
            )
        existing = read_routing_table(output) if output.exists() else []
        known = {(row["sample_id"], row["contig_id"]) for row in existing}
        for row in new_rows:
            key = (row["sample_id"], row["contig_id"])
            if key in known:
                raise ValueError(
                    f"{output} already holds sample {key[0]!r} contig {key[1]!r}"
                )
            known.add(key)
        write_rows(output, existing + new_rows)
    return len(new_rows)


@contextmanager
def locked(output: Path) -> Iterator[None]:
    """Hold an exclusive `flock` on a lock file beside `output`."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.with_name(output.name + ".lock").open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        yield


def write_rows(output: Path, rows: list[dict[str, str]]) -> None:
    """Write rows to a temp file and atomically replace `output`."""
    handle, temp_name = tempfile.mkstemp(
        dir=output.parent, prefix=f".{output.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as temp_file:
            writer = csv.DictWriter(
                temp_file, fieldnames=OUTPUT_FIELDS, delimiter="\t", lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(rows)
        temp_path.replace(output)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quickclade_tsv", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sample-id", required=True)
    parser.add_argument(
        "--min-length",
        type=int,
        default=DEFAULT_MIN_LENGTH,
        help="minimum contig/bin bases for a QuickClade claim (default: 3000)",
    )
    parser.add_argument(
        "--max-k3dif",
        type=float,
        default=DEFAULT_MAX_K3DIF,
        help="max 3-mer distance for per-contig QuickClade claims (default: 0.055)",
    )
    parser.add_argument(
        "--per-bin",
        action="store_true",
        help="allow multi-contig bin rows and skip the per-contig max-k3dif cutoff",
    )
    parser.add_argument("--tiara", type=Path, help="optional Tiara output TSV")
    parser.add_argument(
        "--genomad", type=Path, help="optional geNomad <prefix>_virus_summary.tsv"
    )
    parser.add_argument(
        "--append",
        action="store_true",
        help="add a sample to an existing table; duplicate sample+contig fails",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run QuickClade routing conversion and return process exit code."""
    args = build_parser().parse_args(argv)
    try:
        options = ConvertOptions(
            thresholds=Thresholds(min_length=args.min_length, max_k3dif=args.max_k3dif),
            per_bin=args.per_bin,
            tiara_path=args.tiara,
            genomad_path=args.genomad,
            append=args.append,
        )
        count = convert(
            args.quickclade_tsv, args.output, args.sample_id, options=options
        )
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {count} routing rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
