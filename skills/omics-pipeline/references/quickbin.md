# QuickBin (BBTools 40.05)

High-fidelity metagenomic binning using neural networks with conservative contig merging. Primary internal binner in this pack.

**Last verified:** 2026-11-28
**Tool version/release checked:** QuickBin in BBTools `40.05` via `bryce911/bbtools:40.05` (digest `sha256:b39c1c2a9bbbafefc1662d20607eece9ed4d4db72506760735062df3cd23f6ec`; verified BAM read loading of 431,597 reads vs 0 reads in 39.85)
**Official docs/manual:** https://bbmap.org/tools/quickbin ; https://bbmap.org/
**Release/source:** https://hub.docker.com/r/bryce911/bbtools/tags ; https://github.com/bbushnell/BBTools

- **Citation:** Bushnell and Villada (2026) *Communications Biology* https://doi.org/10.1038/s42003-026-10782-z

## Container Execution

Always use tag **`40.05`** (or newer) and record the resolved image digest in `tasks/METHODS.md`. Do not use `39.85` for BAM inputs: `39.85` had a BAM read-loading bug (`Loaded 2 files and 0 reads` vs `431,597 reads` in `40.05`). Without `-Xmx`, `quickbin.sh` reserves a large default heap (~65 GB on a 247 GB host), so always pass `-Xmx<N>g` right after `quickbin.sh`.

```bash
# Docker (Podman: add --userns=keep-id)
docker pull bryce911/bbtools:40.05
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work \
  bryce911/bbtools:40.05 quickbin.sh --help

# Apptainer / Singularity (HPC)
apptainer exec --bind "$PWD":/work --pwd /work \
  docker://bryce911/bbtools:40.05 quickbin.sh --help
```

## Key Flags

| Flag | Description | Default |
| --- | --- | --- |
| `in=<file>` | Input contigs FASTA | Required |
| `out=<pattern>` | Output bin pattern (`%` expands to per-bin files) | Required |
| `reads=<files>` | Comma-separated sorted BAM/SAM alignments | — |
| `cov=<file>` / `covout=<file>` | Reuse or save coverage table for fast reruns | — |
| `mincluster=` / `minseed=` | Minimum bin size / seed contig length | `50000` / `2500` |
| `cutoff=` | Neural network decision threshold | `0.52` |
| `threads=` | Worker threads (set explicitly, never `auto` on shared nodes) | all cores |
| `readthreads=` / `maxsamples=` | Concurrent BAM loaders / sample merge cap (lower to reduce RAM) | `4` / `8` |
| `report=<file>` | Bin summary table; **always pair with `clade=f`** so spectra are not sent to a remote QuickClade server | — |
| `clade=` | Remote QuickClade bin labeling when `report=` is set; set `clade=f` for offline runs | `t` |

Stringency presets (from strictest to loosest): `xstrict` (`0.6`), `ustrict`, `vstrict`, `strict` (`0.9`), `normal` (`1.0`, default), `loose` (`1.1`), `vloose`, `uloose`, `xloose` (`1.5`), or fine-grained `strictness=<float>`. Use `xstrict` with multiple samples (3-10 optimal) and `strict` with one sample.

## Usage Examples

```bash
# Multi-sample BAM binning (recommended)
mkdir -p bins
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work \
  bryce911/bbtools:40.05 \
  quickbin.sh -Xmx32g in=contigs.fasta out=bins/bin%.fa \
    reads=s1.bam,s2.bam,s3.bam threads=16 xstrict clade=f \
    covout=bins/coverage.txt report=bins/quickbin_report.tsv

# Fast rerun with cached coverage and tuned cutoff
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work \
  bryce911/bbtools:40.05 \
  quickbin.sh -Xmx16g in=contigs.fasta out=bins_rerun/bin%.fa \
    cov=bins/coverage.txt cutoff=0.55 threads=16 clade=f
```

## Notes and Caveats

- Contigs shorter than 2,500 bp (`minseed`) do not seed bins, though they may be recruited.
- Do not mix BBTools `39.85` and `40.05` runs within the same project.
- After binning, run domain triage (**QuickClade** `40.05` + **Tiara** + **geNomad**) before CheckM2/GUNC/EukCC/viromics routing ([binning.md](binning.md)).
