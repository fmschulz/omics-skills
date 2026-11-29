# TM-Vec (GPU option)

Fast protein structure embedding and remote-homology search using ProtT5-derived vector representations.

**Last verified:** 2026-11-28
**Tool version/release checked:** TM-Vec 1.0.2 (original); `valentynbez/tmvec` fork 1.1.0 at commit `6bdf11a` (CLI checked against `src/tmvec/cli.py`, not run); **TM-Vec 2s** noted (Feb 2026 preprint)
**Official docs/manual:** https://github.com/tymor22/tm-vec ; https://github.com/valentynbez/tmvec
**Release/source:** https://github.com/tymor22/tm-vec/releases/tag/1.0.2

- **Citations:** Hamamsy et al. (2023) *Nature Biotechnology* https://doi.org/10.1038/s41587-023-01917-2 ; accelerated update **TM-Vec 2s**: *bioRxiv* https://doi.org/10.64898/2026.02.05.704073 (preprint; check upstream release before starting new large-scale runs).

## When to use

Use on a CUDA GPU node when triaging large sets of divergent hypothetical proteins by structural embedding similarity. On CPU-only hosts or for phage/bacterial hypotheticals, prefer **Phold** or **Baktfold** ([structure.md](structure.md)).

## Installation (pinned fork)

Original `tymor22/tm-vec` (1.0.2) points to `valentynbez/tmvec` for continued maintenance. The fork exposes `tmvec build-db` and `tmvec search` and **requires `--input-fasta`** (its README shows `--query`, which `src/tmvec/cli.py` rejects):

```bash
pixi add --pypi "tmvec @ git+https://github.com/valentynbez/tmvec.git@6bdf11adff9884cff54e4f69927d40edebc80038"
```

Compute nodes without internet need the ProtT5 weights (`prot_t5_xl_uniref50.zip`, Zenodo `4644188`) and TM-Vec weights staged locally and passed via `--tm-vec-model`, `--protrans-model`, and `--local` at `build-db`. Keep the stored model paths valid on compute nodes because `search` reuses them.

## Available Models

| Model | Max Length | Training Set | Use Case |
| --- | --- | --- | --- |
| `tmvec_swiss_model` / `_large` | 300 / 1000 aa | Swiss-Prot | Full-protein searches |
| `tm_vec_cath_model` / `_large` | 300 / 1000 aa | CATH S40 / S100 | Domain searches |

## Commands

```bash
# Build a reference embedding database (writes $TMDB.npz)
tmvec build-db --input-fasta references.faa --output tmvec_db/references

# Search queries (--output is a directory; writes results.tsv and embeddings.npy)
tmvec search \
  --input-fasta queries.faa \
  --database tmvec_db/references.npz \
  --output tmvec_out
```

`tmvec search` returns 5 neighbors per query (`--k-nearest`) and skips sequences longer than 1024 residues. Record the fork commit/version, model name, database checksum, and score cutoffs with the results.
