from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[1]
SKILL = ROOT / "skills" / "bio-interdomain-hgt"
SCRIPT = SKILL / "scripts" / "run_hgt_evidence.py"


def command(
    out: Path,
    context: Path | None = None,
    fixtures: Path | None = None,
    query_domain: str = "ncldv",
    extra: tuple[str, ...] = (),
) -> list[str]:
    f = fixtures or SKILL / "fixtures"
    return [
        "uv",
        "run",
        "--script",
        str(SCRIPT),
        str(f / "forward_hits.tsv"),
        "--arbiter-hits",
        str(f / "arbiter_hits.tsv"),
        "--reciprocal",
        str(f / "reciprocal.tsv"),
        "--context",
        str(context or f / "context.tsv"),
        "--trees",
        str(f / "trees.tsv"),
        "--sampling-depth",
        str(f / "sampling_depth.tsv"),
        "--databases",
        str(f / "databases.json"),
        "--hypotheses",
        str(f / "hypotheses.tsv"),
        "--reflections",
        str(f / "reflections.tsv"),
        "--query-domain",
        query_domain,
        "--out",
        str(out),
        *extra,
    ]


def edited_fixtures(tmp_path: Path, name: str, old: str, new: str) -> Path:
    work = tmp_path / "fixtures"
    shutil.copytree(SKILL / "fixtures", work)
    target = work / name
    assert old in target.read_text(encoding="utf-8")
    target.write_text(
        target.read_text(encoding="utf-8").replace(old, new), encoding="utf-8"
    )
    return work


def run_failing(args: list[str]) -> str:
    result = subprocess.run(args, text=True, capture_output=True, check=False)
    assert result.returncode == 2, result.stdout + result.stderr
    envelope = json.loads(result.stdout.strip().splitlines()[-1])
    assert envelope["ok"] is False
    return str(envelope["error"]["message"])


def candidate_rows(out: Path) -> list[dict[str, str]]:
    lines = (out / "hgt_candidates.tsv").read_text(encoding="utf-8").splitlines()
    header = lines[0].split("\t")
    return [dict(zip(header, line.split("\t"), strict=True)) for line in lines[1:]]


def test_fixture_tree_resolves_tied_reciprocal_hits_and_confirms(
    tmp_path: Path,
) -> None:
    """Both query->euk and locus->ncldv hold; UFBoot+SH-aLRT resolves r2q."""
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, extra=("--verify-checksums",)),
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    row = candidate_rows(out)[0]
    assert row["direction"] == "recipient_to_query"
    assert row["phylogeny_pass"] == "true"  # noqa: S105  # TSV column name, not a secret
    assert row["status"] == "confirmed"
    assert "EukFixture\t1\t20\t5.000000" in (
        out / "lineage_sampling_normalization.tsv"
    ).read_text(encoding="utf-8")
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["confirmed_count"] == 1
    assert manifest["gates"] == [
        "database",
        "forward",
        "reciprocal",
        "context",
        "phylogeny",
        "final",
    ]


def test_supported_tree_disagreeing_with_hit_direction_rejects(tmp_path: Path) -> None:
    """Single-sided hit (r2q) + strongly supported disagreeing tree -> rejected."""
    work = edited_fixtures(
        tmp_path / "a", "arbiter_hits.tsv", "\tncldv\t", "\tbacteria\t"
    )
    trees_path = work / "trees.tsv"
    trees_path.write_text(
        trees_path.read_text(encoding="utf-8").replace(
            "\tEukFixture\t0.97", "\tBacteria;Bacillota\t0.98"
        ),
        encoding="utf-8",
    )
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, fixtures=work), text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    row = candidate_rows(out)[0]
    assert row["status"] == "rejected"
    assert row["phylogeny_pass"] == "false"  # noqa: S105  # TSV column name, not a secret


def test_exploratory_sh_like_veryfasttree_cannot_confirm(tmp_path: Path) -> None:
    work = edited_fixtures(tmp_path, "trees.tsv", "\tufboot\t0.92\t", "\tsh_like\tna\t")
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, fixtures=work), text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    row = candidate_rows(out)[0]
    assert row["phylogeny_pass"] == "false"  # noqa: S105  # TSV column name, not a secret
    assert row["status"] == "candidate"
    assert row["direction"] == "ambiguous"
    assert "sh_like" in row["ambiguity_reason"]


def test_eukaryotic_context_must_be_frame_aware(tmp_path: Path) -> None:
    source = SKILL / "fixtures" / "context.tsv"
    context = tmp_path / "context.tsv"
    context.write_text(
        source.read_text(encoding="utf-8").replace("diamond_blastx", "pyrodigal"),
        encoding="utf-8",
    )
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, context=context), text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stderr
    row = candidate_rows(out)[0]
    assert row["frame_aware_context"] == "false"
    assert row["context_pass"] == "false"  # noqa: S105  # TSV column name, not a secret
    assert row["status"] == "candidate"


def test_percent_scale_support_and_unknown_support_type_fail(tmp_path: Path) -> None:
    work_sup = edited_fixtures(tmp_path / "sup", "trees.tsv", "0.97", "97")
    assert "support" in run_failing(command(tmp_path / "out1", fixtures=work_sup))

    work_type = edited_fixtures(tmp_path / "typ", "trees.tsv", "ufboot", "magic")
    assert "support_type" in run_failing(command(tmp_path / "out2", fixtures=work_type))


def test_unknown_domains_and_bad_checksums_fail(tmp_path: Path) -> None:
    assert "bogus" in run_failing(command(tmp_path / "out1", query_domain="bogus"))

    work_db = edited_fixtures(
        tmp_path / "db",
        "databases.json",
        "09d59f6ab9738165d5e634ebe003a106712de0cf0a460cbe5249f51d3eb81395",
        "0" * 64,
    )
    # Without --verify-checksums, existing file passes fast check
    fast = subprocess.run(
        command(tmp_path / "fast", fixtures=work_db),
        text=True,
        capture_output=True,
        check=False,
    )
    assert fast.returncode == 0, fast.stderr
    # With --verify-checksums, mismatch fails
    assert "checksum mismatch" in run_failing(
        command(tmp_path / "strict", fixtures=work_db, extra=("--verify-checksums",))
    )


def test_min_identity_marks_deep_homology_ambiguous(tmp_path: Path) -> None:
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, extra=("--min-identity", "90")),
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    row = candidate_rows(out)[0]
    assert row["direction"] == "ambiguous"
    assert row["status"] == "candidate"
    assert "82" in row["ambiguity_reason"]
    assert "90" in row["ambiguity_reason"]
    assert (
        json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))[
            "confirmed_count"
        ]
        == 0
    )


def test_failed_run_leaves_no_output_and_rerun_succeeds(tmp_path: Path) -> None:
    bad = edited_fixtures(
        tmp_path, "sampling_depth.tsv", "EukFixture\t20", "EukFixture\t0"
    )
    out = tmp_path / "out"
    assert "positive sampling depth" in run_failing(command(out, fixtures=bad))
    assert not out.exists() or not any(out.iterdir())
    result = subprocess.run(command(out), text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr


def test_deeper_nesting_inside_recipient_confirms_and_shared_ancestor_stays_ambiguous(
    tmp_path: Path,
) -> None:
    # Recipient Eukaryota;Opisthokonta with deeper nesting Eukaryota;Opisthokonta;Fungi
    work = edited_fixtures(
        tmp_path / "deep", "forward_hits.tsv", "EukFixture", "Eukaryota;Opisthokonta"
    )
    for fname in ("sampling_depth.tsv", "trees.tsv"):
        p = work / fname
        p.write_text(
            p.read_text(encoding="utf-8").replace(
                "EukFixture", "Eukaryota;Opisthokonta"
            ),
            encoding="utf-8",
        )
    tpath = work / "trees.tsv"
    tpath.write_text(
        tpath.read_text(encoding="utf-8").replace(
            "Eukaryota;Opisthokonta\tEukaryota;Opisthokonta",
            "Eukaryota;Opisthokonta\tEukaryota;Opisthokonta;Fungi",
        ),
        encoding="utf-8",
    )
    out_deep = tmp_path / "out_deep"
    res_deep = subprocess.run(
        command(out_deep, fixtures=work), text=True, capture_output=True, check=False
    )
    assert res_deep.returncode == 0, res_deep.stderr
    row_deep = candidate_rows(out_deep)[0]
    assert row_deep["status"] == "confirmed"
    assert row_deep["direction"] == "recipient_to_query"

    # Broad shared ancestor Eukaryota across Eukaryota;Opisthokonta vs Eukaryota;SAR
    tpath.write_text(
        "candidate_id\texpected_clade\tnesting_clade\tsupport\tsupport_type\tshalrt\ttree_path\n"
        "virus_gene\tEukaryota;SAR\tEukaryota\t0.98\tufboot\t0.95\tphylogeny/virus_gene/tree.nwk\n",
        encoding="utf-8",
    )
    out_shared = tmp_path / "out_shared"
    res_shared = subprocess.run(
        command(out_shared, fixtures=work), text=True, capture_output=True, check=False
    )
    assert res_shared.returncode == 0, res_shared.stderr
    row_shared = candidate_rows(out_shared)[0]
    assert row_shared["direction"] == "ambiguous"
    assert row_shared["status"] == "candidate"
    assert "ancestor of both" in row_shared["ambiguity_reason"]


def test_fewer_than_five_or_duplicate_hypotheses_fail(tmp_path: Path) -> None:
    work_short = edited_fixtures(tmp_path / "short", "hypotheses.tsv", "H5\t", "")
    lines = (
        (SKILL / "fixtures" / "hypotheses.tsv").read_text(encoding="utf-8").splitlines()
    )
    (work_short / "hypotheses.tsv").write_text(
        "\n".join(lines[:-1]) + "\n", encoding="utf-8"
    )
    assert "five distinct" in run_failing(
        command(tmp_path / "out_short", fixtures=work_short)
    )

    work_dup = edited_fixtures(tmp_path / "dup", "hypotheses.tsv", "H5\t", "H1\t")
    assert "unique" in run_failing(command(tmp_path / "out_dup", fixtures=work_dup))
