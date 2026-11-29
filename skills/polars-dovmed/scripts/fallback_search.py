#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Fallback literature search via Europe PMC or NCBI PMC during API outages.

Accepts the same `query.json` structure as `query_literature.py` (or a direct `--query`)
and returns a compact JSON summary matching `query_literature.py` paper fields. Never
sends personal email addresses unless explicitly supplied via `--email`.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
NCBI_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
NCBI_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
USER_AGENT = "omics-skills-polars-dovmed-fallback/1.0"


def _quote_term(term: str) -> str:
    cleaned = " ".join(term.replace('"', "").split())
    return f'"{cleaned}"' if " " in cleaned else cleaned


def build_query_string(
    queries: Mapping[str, Sequence[Sequence[str]]],
    *,
    year_from: int | None = None,
    source: str = "europepmc",
) -> str:
    """Compile a polars-dovmed `query.json` dict into a Boolean search string."""
    concept_clauses: list[str] = []
    excluded: list[str] = []
    for concept, groups in queries.items():
        if concept.casefold() == "disqualifying_terms":
            excluded.extend(
                _quote_term(term) for group in groups for term in group if term.strip()
            )
            continue
        group_clauses = [
            "("
            + " AND ".join(_quote_term(term) for term in group if term.strip())
            + ")"
            for group in groups
            if any(term.strip() for term in group)
        ]
        if group_clauses:
            concept_clauses.append("(" + " OR ".join(group_clauses) + ")")
    if not concept_clauses:
        raise ValueError("queries file contains no positive search terms")
    query = " OR ".join(concept_clauses)
    if excluded:
        query = f"({query}) NOT ({' OR '.join(excluded)})"
    if year_from is not None:
        if source == "europepmc":
            query = f"({query}) AND PUB_YEAR:[{year_from} TO 2100]"
        else:
            query = f"({query}) AND {year_from}:2100[dp]"
    return query


def _fetch_json(url: str, params: Mapping[str, str], timeout_s: float) -> dict:
    full_url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(full_url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        return json.loads(response.read().decode("utf-8"))


def parse_europe_pmc(raw: Mapping[str, object]) -> tuple[int, list[dict[str, object]]]:
    """Extract total hit count and compact paper dicts from Europe PMC JSON."""
    total = int(raw.get("hitCount") or 0)
    results = (raw.get("resultList") or {}).get("result") or []
    papers: list[dict[str, object]] = []
    for item in results:
        raw_year = item.get("pubYear")
        year = int(raw_year) if raw_year and str(raw_year).isdigit() else None
        papers.append(
            {
                "pmc_id": item.get("pmcid") or "",
                "pmid": item.get("pmid") or "",
                "doi": item.get("doi") or "",
                "title": (item.get("title") or "").strip().rstrip("."),
                "journal": item.get("journalTitle")
                or item.get("bookOrReportDetails")
                or "",
                "year": year,
                "source": "europepmc",
            }
        )
    return total, papers


def parse_ncbi_esummary(
    total: int, raw: Mapping[str, object]
) -> tuple[int, list[dict[str, object]]]:
    """Extract compact paper dicts from NCBI PMC `esummary` JSON."""
    block = raw.get("result") or {}
    uids = block.get("uids") or []
    papers: list[dict[str, object]] = []
    for uid in uids:
        item = block.get(str(uid)) or {}
        pubdate = str(item.get("pubdate") or "")
        year = int(pubdate[:4]) if len(pubdate) >= 4 and pubdate[:4].isdigit() else None
        article_ids = {
            entry.get("idtype"): entry.get("value")
            for entry in item.get("articleids") or []
            if isinstance(entry, dict)
        }
        pmcid = str(article_ids.get("pmcid") or f"PMC{uid}")
        if not pmcid.startswith("PMC"):
            pmcid = f"PMC{pmcid}"
        papers.append(
            {
                "pmc_id": pmcid,
                "pmid": str(article_ids.get("pmid") or ""),
                "doi": str(article_ids.get("doi") or ""),
                "title": str(item.get("title") or "").strip().rstrip("."),
                "journal": str(item.get("fulljournalname") or item.get("source") or ""),
                "year": year,
                "source": "ncbi_pmc",
            }
        )
    return total, papers


def search_europe_pmc(
    query: str, *, max_results: int, timeout_s: float
) -> tuple[dict, int, list[dict[str, object]]]:
    """Run a bounded Europe PMC search."""
    params = {
        "query": query,
        "format": "json",
        "resultType": "core",
        "pageSize": str(max_results),
    }
    raw = _fetch_json(EUROPE_PMC_URL, params, timeout_s)
    total, papers = parse_europe_pmc(raw)
    return raw, total, papers


def search_ncbi_pmc(
    query: str, *, max_results: int, timeout_s: float, email: str = ""
) -> tuple[dict, int, list[dict[str, object]]]:
    """Run a bounded NCBI PMC E-utilities esearch + esummary query."""
    params: dict[str, str] = {
        "db": "pmc",
        "term": query,
        "retmode": "json",
        "retmax": str(max_results),
        "tool": "omics-skills-fallback",
    }
    if email:
        params["email"] = email
    esearch = _fetch_json(NCBI_ESEARCH_URL, params, timeout_s)
    block = esearch.get("esearchresult") or {}
    total = int(block.get("count") or 0)
    id_list = block.get("idlist") or []
    if not id_list:
        return {"esearch": esearch, "esummary": {}}, total, []
    sum_params: dict[str, str] = {
        "db": "pmc",
        "id": ",".join(str(item) for item in id_list),
        "retmode": "json",
        "tool": "omics-skills-fallback",
    }
    if email:
        sum_params["email"] = email
    esummary = _fetch_json(NCBI_ESUMMARY_URL, sum_params, timeout_s)
    total, papers = parse_ncbi_esummary(total, esummary)
    return {"esearch": esearch, "esummary": esummary}, total, papers


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser."""
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--queries-file", type=Path, help="polars-dovmed query.json")
    group.add_argument("--query", help="Direct Boolean search string")
    parser.add_argument(
        "--source",
        choices=("europepmc", "ncbi"),
        default="europepmc",
        help="Fallback API backend (default: europepmc)",
    )
    parser.add_argument("--max-results", type=int, default=20)
    parser.add_argument("--year-from", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument(
        "--email",
        default="",
        help="Optional NCBI contact email (pass only if user explicitly supplied one)",
    )
    parser.add_argument("--save-response", type=Path, default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run fallback search and print compact JSON summary."""
    args = build_parser().parse_args(argv)
    try:
        if args.queries_file is not None:
            queries = json.loads(args.queries_file.read_text(encoding="utf-8"))
            query = build_query_string(
                queries, year_from=args.year_from, source=args.source
            )
        else:
            query = args.query.strip()
            if args.year_from is not None:
                if args.source == "europepmc":
                    query = f"({query}) AND PUB_YEAR:[{args.year_from} TO 2100]"
                else:
                    query = f"({query}) AND {args.year_from}:2100[dp]"
        if args.source == "europepmc":
            raw, total, papers = search_europe_pmc(
                query, max_results=args.max_results, timeout_s=args.timeout
            )
        else:
            raw, total, papers = search_ncbi_pmc(
                query,
                max_results=args.max_results,
                timeout_s=args.timeout,
                email=args.email,
            )
        if args.save_response is not None:
            args.save_response.parent.mkdir(parents=True, exist_ok=True)
            args.save_response.write_text(
                json.dumps(raw, indent=2) + "\n", encoding="utf-8"
            )
        summary = {
            "fallback_source": args.source,
            "query": query,
            "reported_total": total,
            "returned": len(papers),
            "papers": papers,
            "warnings": [
                "Fallback search used (hosted API unavailable); record in report."
            ],
        }
        print(json.dumps(summary, indent=2))
    except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
