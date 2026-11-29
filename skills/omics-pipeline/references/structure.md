# Structure annotation and remote homology

**Last verified:** 2026-11-28
**Tool version/release checked:** Phold v1.3.0 (docs/paper checked); Baktfold v0.4.0 (preprint/docs checked); Foldseek 10-941cd33 (CPU bioconda + static GPU build tested); Boltz v2.2.1; ColabFold v1.6.3; TM-Vec 1.0.2 / `valentynbez/tmvec` 1.1.0 (commit `6bdf11a`) + TM-Vec 2s (preprint)
**Official docs/manual:** https://github.com/gbouras13/phold ; https://github.com/gbouras13/baktfold ; https://github.com/steineggerlab/foldseek ; https://github.com/jwohlwend/boltz ; https://github.com/sokrypton/ColabFold ; https://github.com/valentynbez/tmvec
**Release/source:** https://github.com/gbouras13/phold/releases ; https://github.com/gbouras13/baktfold/releases ; https://github.com/steineggerlab/foldseek/releases/tag/10-941cd33 ; https://github.com/jwohlwend/boltz/releases/tag/v2.2.1 ; https://github.com/sokrypton/ColabFold/releases/tag/v1.6.3

Shared rules (hypotheses, thresholds as results, environment, scheduler, threads): see [../SKILL.md](../SKILL.md). Detailed notes: [boltz.md](boltz.md) and [tm-vec.md](tm-vec.md). Check databases first with `check_databases.py --stage structure` ([databases.md](databases.md)).

## Use when

Sequence search gives weak or no hits (hypothetical proteins), or you need a fold, a multimer/ligand complex, or structural search against PDB/AFDB. Inputs: `proteins.faa` (amino acids), a Boltz YAML for complex prediction, or query PDB/mmCIF structures.

## Tool choice

| Case | Default | Alternative / compute profile |
| --- | --- | --- |
| Phage hypothetical proteins | **Phold** (ProstT5 3Di + Foldseek against >1.36M phage structures; CPU or GPU) | — |
| Bacterial/archaeal hypothetical proteins | **Baktfold** (optional preprint ProstT5 3Di + Foldseek; CPU or GPU) | Sequence HMMs (`pyhmmer`) + Foldseek on predicted models |
| Structure search & clustering | **Foldseek** (`easy-search`, `easy-multimersearch`) | Static GPU build (`--gpu 1`) on NVIDIA GPU with `makepaddedseqdb` |
| Remote-homology embedding triage (GPU) | **TM-Vec** ([tm-vec.md](tm-vec.md); watch **TM-Vec 2s**) | Phold / Baktfold when no GPU or phage/microbial target |
| Monomer, multimer, or protein-ligand complex (GPU) | **Boltz-2** (MIT, CUDA, [boltz.md](boltz.md)) | **ColabFold** (deep local MMseqs2-GPU MSAs); **ESMFold** for fast monomer pre-screen |

## Rules a model would not guess

- **3Di predictions are NOT 3D structures:** Phold (Bouras et al. (2026) *Nucleic Acids Research* https://doi.org/10.1093/nar/gkaf1448) and Baktfold (Bouras et al. (2026) *bioRxiv* https://doi.org/10.64898/2026.03.31.715528, preprint) predict 3Di tokens from sequence via ProstT5 and search them with Foldseek. There is no predicted 3D model, no TM-score, and no lDDT — report the Foldseek E-value/bitscore and label the evidence `3di_prediction`, never "structural match". Note CLI flag spelling: `baktfold --foldseek-gpu` vs `phold --foldseek_gpu` (`phold run --cpu` without GPU).
- **Method strengths:** In remote-homology benchmarks, 3D structure alignment leads for fold detection, embedding search aids function transfer at low sequence identity, and all methods struggle on disordered proteins (Liu et al. (2026) *Genome Biology* https://doi.org/10.1186/s13059-026-04201-z).
- **Foldseek memory & GPU traps:**
  - Always pass `--threads` and `--split-memory-limit` (~80% of allocated RAM). Full AFDB50 with C-alpha coordinates needs ~151 GB RAM; `--sort-by-structure-bits 0` drops coordinates and cuts memory to ~35 GB (changes score ranking, not E-values). Use PDB and AFDB Swiss-Prot on workstations.
  - Foldseek `--gpu 1` requires an NVIDIA Turing+ GPU, a padded DB (`foldseek makepaddedseqdb`), and the **static GPU binary** (`https://mmseqs.com/foldseek/foldseek-linux-gpu.tar.gz`) — the bioconda build silently spun on CPU under `--gpu 1`.
- **Public MSA server approval:** Both `boltz predict --use_msa_server` and `colabfold_batch` (without local MSAs) upload query sequences to public servers. Never pass them without explicit user approval recorded first. AlphaFold3 is excluded (non-commercial license).

## Commands

```bash
# Phage hypotheticals (Phold; drop --cpu and add --foldseek_gpu on NVIDIA GPU)
phold run -i $PHAGE_GBK -o $OUT/phold -t $THREADS -d "$BIO_DB_ROOT/phold/phold_db" --cpu

# Bacterial/archaeal hypotheticals (optional preprint tool; add --foldseek-gpu on NVIDIA GPU)
baktfold proteins -i $HYPOTHETICALS_FAA -o $OUT/baktfold -f -t $THREADS -d "$BIO_DB_ROOT/baktfold/baktfold_db"

# Foldseek search (CPU; add --sort-by-structure-bits 0 for RAM-bound AFDB50)
foldseek easy-search $QUERY "$BIO_DB_ROOT/foldseek/pdb" $OUT/foldseek_hits.tsv $OUT/foldseek_tmp \
  --threads $THREADS --split-memory-limit "${SPLIT_MEM_GB}G"

# Foldseek GPU (NVIDIA + static GPU binary + padded DB)
foldseek makepaddedseqdb "$BIO_DB_ROOT/foldseek/pdb" "$BIO_DB_ROOT/foldseek/pdb_pad"
foldseek easy-search $QUERY "$BIO_DB_ROOT/foldseek/pdb_pad" $OUT/foldseek_hits.tsv $OUT/foldseek_tmp \
  --threads $THREADS --split-memory-limit "${SPLIT_MEM_GB}G" --gpu 1

# Complex against complex
foldseek easy-multimersearch $QUERY_COMPLEX $TARGET_COMPLEX $OUT/multimer_hits.tsv $OUT/foldseek_tmp \
  --threads $THREADS --split-memory-limit "${SPLIT_MEM_GB}G"

# Boltz-2 on GPU (pass --use_msa_server ONLY with recorded user approval)
boltz predict $YAML --out_dir $OUT/boltz
```

## QC gates to record

- Prediction success rate (models finished / requested) and search hit cutoffs are recorded in `structure_hits.tsv`.
- Every hit carries `evidence_type` (`3di_prediction`, `embedding`, or `structure`), target DB release, and no fabricated TM-score/lDDT for 3Di hits.
- GPU Foldseek uses a `makepaddedseqdb` database and static GPU build.
- Explicit user approval is recorded before any public MSA upload.

## Outputs

Under `<run>/structure/`:
- `phold/` or `baktfold/`, `foldseek_hits.tsv`, `boltz/`, optional `tmvec/results.tsv`.
- `structure_hits.tsv` (merged, filtered hits with thresholds and `evidence_type`), `structure_report.md`, and `logs/`.
