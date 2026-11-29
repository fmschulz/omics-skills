from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FALLBACK = ROOT / "skills" / "polars-dovmed" / "scripts" / "fallback_search.py"
QUERY_LIT = ROOT / "skills" / "polars-dovmed" / "scripts" / "query_literature.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_build_query_string_compiles_concepts_and_exclusions() -> None:
    mod = _load("fallback_search", FALLBACK)
    queries = {
        "assemblers": [["metaMDBG"], ["nanoMDBG", "nanopore"]],
        "disqualifying_terms": [["human structural variant"]],
    }
    epmc = mod.build_query_string(queries, year_from=2024, source="europepmc")
    assert "metaMDBG" in epmc
    assert "(nanoMDBG AND nanopore)" in epmc
    assert 'NOT ("human structural variant")' in epmc
    assert "PUB_YEAR:[2024 TO 2100]" in epmc

    ncbi = mod.build_query_string(queries, year_from=2024, source="ncbi")
    assert "2024:2100[dp]" in ncbi


def test_parse_europe_pmc_and_ncbi_esummary() -> None:
    mod = _load("fallback_search", FALLBACK)
    total, papers = mod.parse_europe_pmc(
        {
            "hitCount": 2,
            "resultList": {
                "result": [
                    {
                        "pmcid": "PMC12345",
                        "pmid": "999",
                        "doi": "10.1038/example",
                        "title": "Test paper.",
                        "journalTitle": "Nature",
                        "pubYear": "2025",
                    }
                ]
            },
        }
    )
    assert total == 2
    assert papers == [
        {
            "pmc_id": "PMC12345",
            "pmid": "999",
            "doi": "10.1038/example",
            "title": "Test paper",
            "journal": "Nature",
            "year": 2025,
            "source": "europepmc",
        }
    ]

    total2, papers2 = mod.parse_ncbi_esummary(
        1,
        {
            "result": {
                "uids": ["98765"],
                "98765": {
                    "title": "Another paper.",
                    "fulljournalname": "Bioinformatics",
                    "pubdate": "2026 Jan 10",
                    "articleids": [
                        {"idtype": "pmcid", "value": "PMC98765"},
                        {"idtype": "doi", "value": "10.1093/bioinformatics/test"},
                    ],
                },
            }
        },
    )
    assert total2 == 1
    assert papers2[0]["pmc_id"] == "PMC98765"
    assert papers2[0]["year"] == 2026


def test_detect_dropped_signal_terms_catches_omitted_rare_anchors() -> None:
    mod = _load("query_literature_mod", QUERY_LIT)
    queries = {
        "assemblers": [["metaMDBG"], ["myloasm"], ["long-read"]],
        "disqualifying_terms": [["cuteSV"]],
    }
    dropped = mod.detect_dropped_signal_terms(queries, ["long-read"])
    assert dropped == ["metaMDBG", "myloasm"]
    assert (
        mod.detect_dropped_signal_terms(queries, ["metaMDBG", "myloasm", "long-read"])
        == []
    )
