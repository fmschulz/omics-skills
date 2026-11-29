# Reference databases and `check_databases.py`

**Last verified:** 2026-11-28
**Tool version/release checked:** Catalog entries checked against geNomad DB v1.9, CheckV DB v1.5, GVClass resources v2.1.0, vConTACT3 v232, ViroSync resources v1.3.0, CheckM2 DIAMOND v3, GUNC progenomes_3, EukCC ver_1.2, GTDB R232, GlobDB r232 sylph c1000, Rfam 15.1, Pfam 39.0, Bakta v6.0 light, eggNOG 5.0.2, InterPro 111.0, Phold 1.0.0, Baktfold v0.2.0, Foldseek PDB/AFDB-Swiss-Prot
**Official docs/manual:** https://github.com/fmschulz/omics-skills ; https://globdb.org/ ; https://gtdb.ecogenomic.org/
**Release/source:** [database-catalog.toml](database-catalog.toml)

Shared database inventory for both HPC shared storage and local workstations/laptops. Never hardcode site-specific database paths in scripts or reports.

## Configuring `BIO_DB_ROOT`

`check_databases.py` resolves the database root in this order:

1. `--root /path/to/dbs`
2. Environment variable `BIO_DB_ROOT` (standard on HPC shared filesystems)
3. Project-local `config/databases.toml`:

```toml
root = "/path/to/databases"
```

Export `BIO_DB_ROOT` for downstream commands from either source:

```bash
eval "$(uv run --script "$SKILL_DIR/scripts/check_databases.py" --export)"
```

## Checking a stage before running it

```bash
# Check databases for a stage (exits 0 if required entries are present, 1 if missing)
uv run --script "$SKILL_DIR/scripts/check_databases.py" --stage binning
uv run --script "$SKILL_DIR/scripts/check_databases.py" --stage viromics --stage viromics-giant-virus
uv run --script "$SKILL_DIR/scripts/check_databases.py" --stage viromics-endogenized
uv run --script "$SKILL_DIR/scripts/check_databases.py" --all --json
```

Missing entries print their upstream URL and install command. Download databases once into `$BIO_DB_ROOT` and record their release, download date, and checksum in `tasks/METHODS.md`.

## Stage IDs in `database-catalog.toml`

| Stage ID | Required databases | Optional databases |
| --- | --- | --- |
| `domain-triage` | `quickclade`, `genomad`, `gvclass`, `eukcc` | `gtdbtk` (HPC) |
| `reads-qc-mapping` | — | `sylph_globdb_c1000` |
| `binning` | `quickclade`, `checkm2`, `gunc`, `eukcc` | `gtdbtk` (HPC) |
| `gene-calling` | `rfam` | — |
| `annotation` | `pfam`, `eggnog` | `bakta_light`, `interpro`, `baktfold` |
| `viromics` | `genomad`, `checkv` | — |
| `viromics-giant-virus` | `gvclass` (sufficient without vConTACT3) | — |
| `viromics-phage` | `genomad`, `checkv`, `vcontact3` | `phold` |
| `viromics-endogenized` | `virosync` | — |
| `viromics-other` | `genomad`, `checkv` | — |
| `structure` | `foldseek_pdb` | `foldseek_swissprot`, `phold`, `baktfold` |

## HPC vs workstation/laptop database sizing

- **Prokaryote taxonomy:** Use full `gtdb_r232` with GTDB-Tk on HPC (~100 GB disk, ~140 GB RAM for `bac120`). On a workstation/laptop, use QuickClade (`refseqA48_with_ribo.spectra.gz` or custom `cladeloader.sh` spectra), `sylph` on GlobDB r232 (`c1000` ~8.1 GB; Speth et al. (2025) *Bioinformatics Advances* https://doi.org/10.1093/bioadv/vbaf280), or marker-gene phylogenies.
- **QuickClade spectra:** BBTools 40.05 omits the bundled spectra file. Extract `/bbmap/resources/refseqA48_with_ribo.spectra.gz` once from `bryce911/bbtools:39.85` into `$BIO_DB_ROOT/quickclade/` (or build a custom spectra file with `cladeloader.sh`) so BBTools 40.05 runs completely offline.
- **Bakta & Foldseek:** Use `bakta_light` (~3.9 GB) and `foldseek_pdb` / `foldseek_swissprot` on workstations; use Bakta full (~84 GB) and Foldseek AFDB50 (or `--sort-by-structure-bits 0`) on HPC.
