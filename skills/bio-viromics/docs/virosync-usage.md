# ViroSync Usage Guide (Endogenized Virus / EVE Detection)

**Last verified:** 2026-11-28
**Tool version/release checked:** ViroSync v1.3.1 (resource bundle v1.3.0; README and CLI verified from `NeLLi-team/virosync`)
**Official docs/manual:** https://nelli-team.github.io/virosync/ ; https://github.com/NeLLi-team/virosync
**Release/source:** https://github.com/NeLLi-team/virosync ; `oras://ghcr.io/nelli-team/virosync:1.3.1`

ViroSync detects and characterizes endogenous viral elements (EVEs, including giant endogenous viral elements / GEVEs) in assembled eukaryotic genomes. It identifies viral markers, walks flanking host genes to refine integration boundaries, evaluates direct repeats, and outputs accepted EVE calls with supporting evidence. Runs on CPUs by default (no GPU required).

- **License note:** ViroSync is distributed for non-commercial use under its repository `LICENSE`.

## Installation

### Apptainer / Singularity (recommended on HPC)

The container bundles ViroSync, its environment, and its pinned `prodigal-gv` build, without the reference databases. Bind a persistent host directory to `/db` and download resources once (~11.6 GB download, ~25.7 GB installed, ~37.3 GB peak during setup):

```bash
apptainer pull virosync_1.3.1.sif oras://ghcr.io/nelli-team/virosync:1.3.1
mkdir -p "$BIO_DB_ROOT/virosync"
apptainer run -B "$BIO_DB_ROOT:/db" virosync_1.3.1.sif setup-resources
apptainer run -B "$BIO_DB_ROOT:/db" virosync_1.3.1.sif verify-resources
```

### Pixi checkout (Linux x86-64)

```bash
git clone https://github.com/NeLLi-team/virosync.git
cd virosync
pixi install --locked
pixi run setup-prodigal-gv
pixi run setup-virosync-resources
```

## Smoke test and production runs

Run the bundled example first (`test-1` must report `status=success`, `predictions=17`, `accepted=1` with resource bundle v1.3.0):

```bash
# Container
apptainer run -B "$BIO_DB_ROOT:/db" -B "$PWD:$PWD" virosync_1.3.1.sif example "$PWD/example-out"

# Production run on eukaryotic genome FASTA(s) (.fna, .fasta, or .fa; directory or path list)
apptainer run -B "$BIO_DB_ROOT:/db" -B "$PWD:$PWD" virosync_1.3.1.sif \
  -i "$PWD/euk_genomes" -o "$PWD/$OUT/virosync" \
  -w 1 --threads-per-worker "$THREADS"

# Pixi checkout equivalent (pass --config config/orchestration.yaml as needed)
pixi run virosync -i euk_genomes/ -o "$OUT/virosync" \
  --config config/orchestration.yaml -w 3 --threads-per-worker 16
```

## Key flags and outputs

- `-i`: uncompressed `.fna`/`.fasta`/`.fa` file, directory of FASTAs, or file listing one FASTA path per line.
- `--frameshift-screening`: off by default; enable for frameshift-sensitive marker detection on fragmented or degraded EVEs.
- `--plots`: off by default; enables rendered notebook figures alongside tables.
- **Root output:** `batch_summary.tsv` (status and candidate/accepted counts per genome).
- **Per-genome outputs:**
  - `phase3_synthesis/virosync_predictions.tsv` and `virosync_predictions.gff3` (accepted EVE calls and coordinates)
  - `virosync_predictions_detailed.tsv` (all candidates with full marker/boundary evidence)
  - `virosync_repeat_candidates.tsv` (same-orientation repeat pairs linked to candidates)
- **Gene calling compatibility:** ViroSync pins standalone `prodigal-gv` 2.11.0 (`-p meta`) with a capacity patch; keep standalone `prodigal-gv` when matching ViroSync coordinates outside ViroSync.
