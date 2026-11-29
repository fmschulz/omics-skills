# Protein families

**Last verified:** 2026-11-28
**Tool version/release checked:** MMseqs2 release 18-8cc5c (`easy-cluster` / `easy-linclust`); Proteinortho 6.3.7
**Official docs/manual:** https://github.com/soedinglab/MMseqs2/wiki ; https://gitlab.com/paulklemm_PHD/proteinortho
**Release/source:** https://github.com/soedinglab/MMseqs2/releases ; https://gitlab.com/paulklemm_PHD/proteinortho/-/releases

Shared rules (comparative axes, environment, threads, scheduler): see [../SKILL.md](../SKILL.md). This page covers clustering proteins across query and reference genomes for per-family copy-number tables (`family_copy_number_comparison.tsv`).

## Use when

You need proteins from a query genome and its references grouped into homolog families or orthogroups to compare presence/absence and copy numbers. Inputs: one `proteins.faa` per genome from the same gene caller (compare like with like), with headers formatted as `<genome>~<protein>`.

## Tool choice

| Case | Default | Alternative |
| --- | --- | --- |
| Homolog clusters (any scale) | `mmseqs easy-cluster` | `mmseqs easy-linclust` for very large proteomes when runtime/RAM force a linear pass (note: splits some divergent families) |
| Orthology on small/medium genome sets | `proteinortho` | — |

## Rules a model would not guess

- **Homolog clusters are not orthogroups:** `mmseqs easy-cluster` groups paralogs into the same cluster. Report results as homolog clusters and count copies per cluster per genome. Use Proteinortho when (co-)ortholog resolution is required.
- **Header-prefix corruption in MMseqs2:** MMseqs2 strips database prefixes containing `|` (`sp|`, `tr|`, `ref|`, `gb|`, `pdb|`, `lcl|`, `bbs|`) and can drop `gi|` prefixes from cluster tables. Rewrite headers to `<genome>~<protein>` (no `~` inside genome names) before concatenating, then recover the genome with `split($2, id, "~")`.
- **Explicit memory and thresholds:** MMseqs2 defaults to all CPUs, `--split-memory-limit 0` (all physical RAM, ignoring cgroup/Slurm limits), and `--min-seq-id 0.0`. Always pass `--threads`, `--split-memory-limit` (about 80% of allocated RAM), `--min-seq-id`, `-c`, and `--cov-mode` (e.g. `--cov-mode 0` for bidirectional coverage) and record them in `tasks/METHODS.md`.
- **Linclust sensitivity tradeoff:** `easy-linclust` (Steinegger and Söding (2018) *Nature Communications* https://doi.org/10.1038/s41467-018-04964-5) is linear-time but less sensitive than `easy-cluster` and can split divergent families, producing false "query-specific" calls. Verify focal copy-number differences with `easy-cluster` or profile HMMs.

## Commands

```bash
# Prefix headers safely before concatenating: <genome>~<protein>
for faa in proteomes/*.faa; do
  g=$(basename "$faa" .faa)
  awk -v g="$g" '/^>/{sub(/^>/, ">" g "~"); print; next} {print}' "$faa"
done > "$OUT/all_proteins.faa"

# Homolog clustering (default)
mmseqs easy-cluster "$OUT/all_proteins.faa" "$OUT/clusters" "$OUT/tmp" \
  --min-seq-id 0.3 -c 0.5 --cov-mode 0 \
  --threads "$THREADS" --split-memory-limit "${SPLIT_MEM_GB}G"

# Fast linear alternative for very large datasets
mmseqs easy-linclust "$OUT/all_proteins.faa" "$OUT/linclust" "$OUT/tmp" \
  --min-seq-id 0.3 -c 0.5 --cov-mode 0 \
  --threads "$THREADS" --split-memory-limit "${SPLIT_MEM_GB}G"

# Orthology on small/medium sets (Lechner et al. (2011) BMC Bioinformatics https://doi.org/10.1186/1471-2105-12-124)
proteinortho -project=families -cpus="$THREADS" proteomes/*.faa
```

## QC gates to record

- Gene caller is identical across query and reference proteomes, or caller differences are stated.
- Clustering thresholds (`--min-seq-id`, `-c`, `--cov-mode`), thread count, and `--split-memory-limit` are recorded.
- Cluster membership counts match total input protein counts (no silent ID collisions or stripped prefixes).

## Outputs

Under `<run>/protein-families/`:
- `clusters_cluster.tsv` and `clusters_rep_seq.fasta` (or `families.proteinortho.tsv`)
- `family_copy_number_comparison.tsv` (columns per rule 3 of [../SKILL.md](../SKILL.md))
- `logs/`
