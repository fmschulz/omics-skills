from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "omics-pipeline" / "scripts" / "check_databases.py"
CATALOG = ROOT / "skills" / "omics-pipeline" / "references" / "database-catalog.toml"


def run_check(
    *args: str, env_override: dict[str, str] | None = None, cwd: Path = ROOT
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("BIO_DB_ROOT", None)
    if env_override:
        env.update(env_override)
    return subprocess.run(
        ["uv", "run", "--script", str(SCRIPT), *args],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def test_catalog_loads_and_covers_viromics_branches_separately(tmp_path: Path) -> None:
    res = run_check(
        "--root", str(tmp_path), "--stage", "viromics-giant-virus", "--json"
    )
    assert res.returncode == 1
    payload = json.loads(res.stdout)
    names = [item["name"] for item in payload["databases"]]
    assert names == ["gvclass"]
    assert "vcontact3" not in names

    phage = run_check("--root", str(tmp_path), "--stage", "viromics-phage", "--json")
    assert phage.returncode == 1
    assert [item["name"] for item in json.loads(phage.stdout)["databases"]] == [
        "genomad",
        "checkv",
        "vcontact3",
    ]

    other = run_check("--root", str(tmp_path), "--stage", "viromics-other", "--json")
    assert other.returncode == 1
    assert [item["name"] for item in json.loads(other.stdout)["databases"]] == [
        "genomad",
        "checkv",
    ]

    eve = run_check(
        "--root", str(tmp_path), "--stage", "viromics-endogenized", "--json"
    )
    assert eve.returncode == 1
    assert [item["name"] for item in json.loads(eve.stdout)["databases"]] == [
        "virosync"
    ]


def test_resolves_root_from_config_file_and_exports_quoted_env(tmp_path: Path) -> None:
    db_root = tmp_path / "my dbs"
    db_root.mkdir()
    cfg = tmp_path / "config" / "databases.toml"
    cfg.parent.mkdir()
    cfg.write_text(f'root = "{db_root}"\n', encoding="utf-8")

    res = run_check("--config", str(cfg), "--export", cwd=tmp_path)
    assert res.returncode == 0, res.stderr
    assert res.stdout.strip() == f"export BIO_DB_ROOT='{db_root.resolve()}'"


def test_present_stage_passes_even_when_optional_db_is_missing(tmp_path: Path) -> None:
    # `binning` requires quickclade, checkm2, gunc, eukcc; gtdbtk is optional.
    for rel in (
        "quickclade/refseqA48_with_ribo.spectra.gz",
        "checkm2/CheckM2_database/uniref100.KO.1.dmnd",
        "gunc/gunc_db/gunc_db_progenomes3.dmnd",
        "eukcc/eukcc2_db_ver_1.2/marker.hmm",
    ):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("ok\n", encoding="utf-8")

    res = run_check("--stage", "binning", env_override={"BIO_DB_ROOT": str(tmp_path)})
    assert res.returncode == 0, res.stdout + res.stderr
    assert "checkm2\tpresent" in res.stdout
    assert "gtdbtk" not in res.stdout

    # Including optional still succeeds because optional entries do not fail the gate.
    with_opt = run_check(
        "--stage",
        "binning",
        "--include-optional",
        env_override={"BIO_DB_ROOT": str(tmp_path)},
    )
    assert with_opt.returncode == 0, with_opt.stdout + with_opt.stderr
    assert "gtdbtk\tmissing\ttrue" in with_opt.stdout


def test_named_optional_database_fails_when_missing(tmp_path: Path) -> None:
    res = run_check("--root", str(tmp_path), "--name", "gtdbtk")
    assert res.returncode == 1
    assert "gtdbtk\tmissing" in res.stdout
    assert "install hints" in res.stdout


def test_missing_root_returns_config_error(tmp_path: Path) -> None:
    res = run_check("--stage", "viromics", cwd=tmp_path)
    assert res.returncode == 2
    assert "BIO_DB_ROOT" in res.stderr
