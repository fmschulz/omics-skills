from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[1]
SKILL = ROOT / "skills" / "bio-viromics"
SCRIPT = SKILL / "scripts" / "build_viromics_evidence.py"


def command(
    out: Path,
    hypotheses: Path | None = None,
    metrics: Path | None = None,
    comparative: Path | None = None,
    resources: Path | None = None,
    extra: tuple[str, ...] = (),
) -> list[str]:
    fixture = SKILL / "fixtures"
    return [
        "uv",
        "run",
        "--script",
        str(SCRIPT),
        str(metrics or fixture / "metrics.tsv"),
        "--resources",
        str(resources or fixture / "resources.json"),
        "--hypotheses",
        str(hypotheses or fixture / "hypotheses.tsv"),
        "--reflections",
        str(fixture / "reflections.tsv"),
        "--comparative-dir",
        str(comparative or fixture / "comparative"),
        "--out",
        str(out),
        *extra,
    ]


def test_viromics_bundle_has_pinned_resources_comparative_axes_and_reflections(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    result = subprocess.run(command(out), text=True, capture_output=True, check=False)
    assert result.returncode == 0, result.stderr
    expected = {
        "marker_census.tsv",
        "family_copy_number_comparison.tsv",
        "conserved_neighborhoods.tsv",
        "ncRNA_census.tsv",
        "hypothesis_register.tsv",
        "intermediate_reflections.tsv",
        "genome_size_frontier.tsv",
        "run_manifest.json",
    }
    assert expected <= {path.name for path in out.iterdir()}
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["hypothesis_count"] == 5
    assert manifest["branches"] == ["phage", "giant_virus"]
    assert "query\tquery\tfixturevirus\t1200" in (
        out / "genome_size_frontier.tsv"
    ).read_text(encoding="utf-8")


def test_giant_virus_branch_succeeds_with_gvclass_alone(tmp_path: Path) -> None:
    db = tmp_path / "gvclass_db"
    db.mkdir()
    (db / "markers.hmm").write_text("hmm\n", encoding="utf-8")
    resources = tmp_path / "gv_resources.json"
    resources.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "branches": ["giant_virus"],
                "resources": {
                    "gvclass": {"version": "2.1.0", "sha256": "tool-pin"},
                    "gvclass_db": {
                        "version": "2.1.0",
                        "path": str(db),
                        "kind": "directory",
                        "sha256": "recorded-digest",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, resources=resources), text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["branches"] == ["giant_virus"]
    assert set(manifest["resources"]) == {"gvclass", "gvclass_db"}


def test_endogenized_branch_accepts_virosync_resources(tmp_path: Path) -> None:
    db = tmp_path / "virosync_db"
    db.mkdir()
    (db / "bundle.tsv").write_text("v1.3.0\n", encoding="utf-8")
    resources = tmp_path / "eve_resources.json"
    resources.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "branches": ["endogenized"],
                "resources": {
                    "virosync": {"version": "1.3.1", "sha256": "tool-pin"},
                    "virosync_db": {
                        "version": "1.3.0",
                        "path": str(db),
                        "kind": "directory",
                        "sha256": "recorded-digest",
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, resources=resources), text=True, capture_output=True, check=False
    )
    assert result.returncode == 0, result.stdout + result.stderr
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["branches"] == ["endogenized"]


def test_missing_branches_in_resources_is_rejected(tmp_path: Path) -> None:
    raw = json.loads(
        (SKILL / "fixtures" / "resources.json").read_text(encoding="utf-8")
    )
    raw.pop("branches", None)
    no_branches = tmp_path / "no_branches.json"
    no_branches.write_text(json.dumps(raw), encoding="utf-8")
    res = subprocess.run(
        command(tmp_path / "out", resources=no_branches),
        text=True,
        capture_output=True,
        check=False,
    )
    assert res.returncode == 2
    assert "branches" in res.stderr


def test_fewer_than_five_or_duplicate_hypotheses_are_rejected(tmp_path: Path) -> None:
    source_lines = (
        (SKILL / "fixtures" / "hypotheses.tsv").read_text(encoding="utf-8").splitlines()
    )
    short = tmp_path / "short.tsv"
    short.write_text("\n".join(source_lines[:-1]) + "\n", encoding="utf-8")
    res_short = subprocess.run(
        command(tmp_path / "out_short", hypotheses=short),
        text=True,
        capture_output=True,
        check=False,
    )
    assert res_short.returncode == 2
    assert "five distinct" in res_short.stderr

    dup = tmp_path / "dup.tsv"
    dup.write_text(
        "\n".join([*source_lines[:-1], source_lines[-1].replace("H5\t", "H1\t")])
        + "\n",
        encoding="utf-8",
    )
    res_dup = subprocess.run(
        command(tmp_path / "out_dup", hypotheses=dup),
        text=True,
        capture_output=True,
        check=False,
    )
    assert res_dup.returncode == 2
    assert "unique" in res_dup.stderr


def test_hypotheses_without_technical_or_null_row_are_rejected(tmp_path: Path) -> None:
    only_bio = tmp_path / "hypotheses.tsv"
    only_bio.write_text(
        "hypothesis_id\thypothesis\ttype\tstatus\tevidence\trevision_stage\n"
        "H1\ta\tbiological\tsupported\tmarkers\tfinal\n"
        "H2\tb\tbiological\tweakened\tmarkers\tfinal\n"
        "H3\tc\tbiological\tweakened\tmarkers\tfinal\n"
        "H4\td\tbiological\tweakened\tmarkers\tfinal\n"
        "H5\te\tbiological\tweakened\tmarkers\tfinal\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        command(tmp_path / "out", hypotheses=only_bio),
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert "technical or null" in result.stderr


def test_real_database_directories_and_verify_checksums(tmp_path: Path) -> None:
    fixture = SKILL / "fixtures"
    database = tmp_path / "genomad-db"
    database.mkdir()
    (database / "a.txt").write_text("alpha\n", encoding="utf-8")
    (database / "b.txt").write_text("beta\n", encoding="utf-8")
    digest = hashlib.sha256()
    for path in sorted(database.iterdir()):
        digest.update(path.name.encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).hexdigest().encode())
        digest.update(b"\n")
    resources = json.loads((fixture / "resources.json").read_text(encoding="utf-8"))
    for name in ("genomad_db", "checkv_db", "gvclass_db", "vcontact3_db"):
        resources["resources"][name].update(
            {"path": str(database), "kind": "directory", "sha256": digest.hexdigest()}
        )
    resource_path = tmp_path / "resources.json"
    resource_path.write_text(json.dumps(resources), encoding="utf-8")
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, resources=resource_path, extra=("--verify-checksums",)),
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    manifest = json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["resources"]["genomad_db"]["kind"] == "directory"

    # Bad checksum fails when --verify-checksums is requested
    resources["resources"]["genomad_db"]["sha256"] = "0" * 64
    bad_path = tmp_path / "bad_resources.json"
    bad_path.write_text(json.dumps(resources), encoding="utf-8")
    bad = subprocess.run(
        command(
            tmp_path / "bad_out", resources=bad_path, extra=("--verify-checksums",)
        ),
        text=True,
        capture_output=True,
        check=False,
    )
    assert bad.returncode == 2
    assert "checksum mismatch" in bad.stderr


def test_below_literature_min_is_classified_as_fragment_flag(tmp_path: Path) -> None:
    metrics = tmp_path / "metrics.tsv"
    metrics.write_text(
        "genome\trole\tgroup\tgenome_size\tgene_count\tliterature_min\tliterature_max\tliterature_doi\n"
        "q1\tquery\tgv\t15000\t12\t100000\t2500000\t10.1038/s44298-024-00069-7\n"
        "r1\treference\tgv\t300000\t250\t100000\t2500000\t10.1038/s44298-024-00069-7\n"
        "r2\treference\tgv\t500000\t450\t100000\t2500000\t10.1038/s44298-024-00069-7\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    res = subprocess.run(
        command(out, metrics=metrics), text=True, capture_output=True, check=False
    )
    assert res.returncode == 0, res.stderr
    assert "below_literature_min" in (out / "genome_size_frontier.tsv").read_text(
        encoding="utf-8"
    )


def test_failed_run_leaves_no_output_and_the_rerun_succeeds(tmp_path: Path) -> None:
    source = (
        (SKILL / "fixtures" / "metrics.tsv").read_text(encoding="utf-8").splitlines()
    )
    header, rows = source[0], source[1:]
    no_references = tmp_path / "metrics.tsv"
    no_references.write_text(
        "\n".join([header, *(row for row in rows if "\treference\t" not in row)])
        + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    result = subprocess.run(
        command(out, metrics=no_references), text=True, capture_output=True, check=False
    )
    assert result.returncode == 2
    envelope = json.loads(result.stdout.strip().splitlines()[-1])
    assert envelope["ok"] is False
    assert "two same-group references" in envelope["error"]["message"]
    assert not out.exists() or not any(out.iterdir())
    rerun = subprocess.run(command(out), text=True, capture_output=True, check=False)
    assert rerun.returncode == 0, rerun.stderr


REQUIRED = {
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


def comparative_without(tmp_path: Path, table: str, column: str) -> Path:
    work = tmp_path / f"no-{column}"
    shutil.copytree(SKILL / "fixtures" / "comparative", work)
    rows = [
        line.split("\t")
        for line in (work / table).read_text(encoding="utf-8").splitlines()
    ]
    index = rows[0].index(column)
    kept = ["\t".join(row[:index] + row[index + 1 :]) for row in rows]
    (work / table).write_text("\n".join(kept) + "\n", encoding="utf-8")
    return work


def test_comparative_table_without_a_required_column_is_rejected(
    tmp_path: Path,
) -> None:
    for table, columns in REQUIRED.items():
        for column in columns:
            work = comparative_without(tmp_path, table, column)
            out = tmp_path / f"out-{table}-{column}"
            result = subprocess.run(
                command(out, comparative=work),
                text=True,
                capture_output=True,
                check=False,
            )
            assert result.returncode == 2
            envelope = json.loads(result.stdout.strip().splitlines()[-1])
            assert envelope["ok"] is False
            assert table in envelope["error"]["message"]
            assert column in envelope["error"]["message"]
            shutil.rmtree(work)
