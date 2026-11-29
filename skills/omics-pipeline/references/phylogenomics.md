# Phylogenomics

**Last verified:** 2026-11-28
**Tool version/release checked:** VeryFastTree v4.0.5; IQ-TREE v3.1.4 (`iqtree3`); ETE Toolkit 4.4.0 (`ete4`); MAFFT v7.526; FAMSA v2.5.2 (docs checked); ClipKIT v2.14.0; trimAl v1.5.1
**Official docs/manual:** https://github.com/citiususc/veryfasttree ; https://iqtree.github.io/doc/ ; https://github.com/refresh-bio/FAMSA ; https://github.com/JLSteenwyk/ClipKIT ; https://etetoolkit.github.io/ete/
**Release/source:** https://github.com/citiususc/veryfasttree/releases/tag/v4.0.5 ; https://github.com/iqtree/iqtree3/releases/tag/v3.1.4 ; https://github.com/refresh-bio/FAMSA/releases/tag/v2.5.2 ; https://github.com/JLSteenwyk/ClipKIT/releases/tag/v2.14.0 ; https://github.com/etetoolkit/ete/releases/tag/4.4.0

Shared rules (hypotheses, thresholds as results, environment, scheduler, threads): see [../SKILL.md](../SKILL.md). This page holds the phylogenomics order and traps.

## Use when

You need marker alignments, rapid placement trees, high-accuracy ML trees, support values, or the closest relatives of a query genome. Inputs: unaligned marker FASTA files (one per marker), reference files with recorded SHA-256 checksums, and the literature-derived playbook for the inferred group.

## Tool choice (run `VeryFastTree` first, then `IQ-TREE 3`)

| Step / Case | Default | Use the alternative when |
| --- | --- | --- |
| Alignment | **MAFFT** `--auto` (small/medium sets) | large marker or protein-family alignments: **FAMSA2** (`famsa`; add `-medoidtree` for huge sets) |
| Trimming | **ClipKIT** (`smart-gap`, preserves phylogenetically informative sites) | **trimAl** `-automated1` to reproduce a prior pipeline |
| **Step 1: Fast initial tree & placement** | **VeryFastTree** (always run first — much faster than IQ-TREE for screening, rooting checks, long-branch/contaminant triage, and `>2,000` taxa) | `iqtree3 --fast` when rapid ML tree output in IQ-TREE format is preferred |
| **Step 2: High-accuracy final tree** | **IQ-TREE 3** (`iqtree3` with `-m MFP -B 1000 --alrt 1000` and checkpoints, up to ~2,000 taxa) | keep **VeryFastTree** alone for `>2,000` taxa (add `-disk-computing` when RAM is tight) |
| Tree handling (root, prune, collapse, distances) | **ETE 4** (`ete4`, replaces `ete3`) | — |

## Rules a model would not guess

- **Two-stage tree workflow:** Run **VeryFastTree** FIRST on every trimmed alignment to inspect topology, spot long-branch contaminants or misaligned sequences, and narrow down the focal clade quickly. Once the alignment and taxon sampling are clean, run **IQ-TREE 3** (`iqtree3`, Wong et al. (2026) *Molecular Biology and Evolution* https://doi.org/10.1093/molbev/msag117) for higher-accuracy publication/hypothesis-testing trees. Use `iqtree3 --fast` (parsimony/BIONJ + NNI refinement) when you want a fast IQ-TREE screening pass without full tree search.
- **Large alignments with FAMSA2:** FAMSA2 (Gudyś et al. (2026) *Nature Biotechnology* https://doi.org/10.1038/s41587-026-03095-3) scales to huge protein sets where MAFFT stalls; pass `-t` <= physical core count (oversubscribing cores slows FAMSA) and `-medoidtree` for very large inputs.
- **ClipKIT trimming:** ClipKIT keeps phylogenetically informative sites rather than stripping columns blindly (Steenwyk et al. (2020) *PLOS Biology* https://doi.org/10.1371/journal.pbio.3001007); record the mode (`smart-gap` default).
- **Support normalization (0-1 scale):** VeryFastTree reports SH-like support on `0-1`. IQ-TREE reports `SH-aLRT/UFBoot` on `0-100` as one label (`98.7/100`). Normalize all support to `0-1`, keep `sh_alrt` and `ufboot` as separate rows, and never mix `0-1` and `0-100` values.
- **ETE 4 Newick trap:** ETE's default parser rejects IQ-TREE `SH-aLRT/UFBoot` labels. Load with `parser=1` and parse `node.name` **before** rerooting (node names move with nodes rather than branches on rerooting). After midpoint rooting, guard against `node.support is None`.
- **Threads, memory, seeds, and checkpoints:** Always pass a fixed positive `--seed` and explicit thread count (`-T $THREADS`, never `-T AUTO` on shared nodes; `-mem ${MEM_GB}G` on RAM-capped hosts). Keep VeryFastTree's deterministic mode (`-threads-mode 1`). Resume an interrupted IQ-TREE 3 run by repeating the exact same command (`--redo` discards checkpoints).
- **Support thresholds:** Record project thresholds explicitly (typical IQ-TREE strong support: SH-aLRT `>=0.80` and UFBoot `>=0.95`; VeryFastTree exploratory support: `>=0.70` moderate, `>=0.90` strong). Separate well-supported relatives from weak placements in `closest_relatives.tsv`.

## Commands

```bash
# 1. Align and trim per marker
mafft --auto --thread $THREADS $FASTA > $OUT/$M/alignment.fasta
# Large marker sets: famsa -t $THREADS $FASTA $OUT/$M/alignment.fasta
clipkit $OUT/$M/alignment.fasta -o $OUT/$M/trimmed.fasta
# Alternative: trimal -in $OUT/$M/alignment.fasta -out $OUT/$M/trimmed.fasta -automated1

# 2. Run VeryFastTree FIRST for fast placement, QC, and long-branch screening (-nt for DNA)
VeryFastTree -boot 1000 -seed $SEED -threads $THREADS $OUT/$M/trimmed.fasta > $OUT/$M/veryfasttree.nwk

# 3. Run IQ-TREE 3 for higher-accuracy final tree (repeat exact command to resume from checkpoint)
iqtree3 -s $OUT/$M/trimmed.fasta -m MFP -B 1000 --alrt 1000 --seed $SEED -T $THREADS -mem ${MEM_GB}G
# Fast IQ-TREE screening alternative (no full bootstrap search):
# iqtree3 -s $OUT/$M/trimmed.fasta -m LG+G --fast --seed $SEED -T $THREADS -mem ${MEM_GB}G
```

Parse an IQ-TREE tree and guard a rooted VeryFastTree tree with `ete4`:

```python
from ete4 import Tree

t = Tree(open("trimmed.fasta.treefile"), parser=1)  # read labels before rerooting
for node in t.traverse():
    if not node.is_leaf and "/" in (node.name or ""):
        sh_alrt, ufboot = (float(v) / 100.0 for v in node.name.split("/"))
        node.add_props(sh_alrt=sh_alrt, ufboot=ufboot)

v = Tree(open("veryfasttree.nwk"))
v.set_outgroup(v.get_midpoint_outgroup())
for node in list(v.traverse()):
    if not node.is_leaf and not node.is_root and node.support is not None and node.support < 0.70:
        node.delete()
```

## QC gates to record

- Reference SHA-256 checksums, positive seed, thread count, and alignment/trimming tools are recorded.
- Initial `VeryFastTree` check was inspected for long-branch artifacts or contaminants before running final `IQ-TREE 3`.
- Internal support is normalized to `0-1` without mixing IQ-TREE and VeryFastTree conventions.
- IQ-TREE BIC-selected model, log-likelihood, tree length, proportion of invariable sites, and Gamma shape are logged.
- Every input sequence appears in the tree; unmet support thresholds are reported as results.

## Outputs

Under `<run>/phylogenomics/`:
- `trees/{marker_id}/`: `alignment.fasta`, `trimmed.fasta`, `veryfasttree.nwk`, `trimmed.fasta.treefile` (final IQ-TREE 3), and `support.tsv` (`node_index`, `support_type`, `raw_support`, `normalized_support`).
- `closest_relatives.tsv`, `relatives/{accession}/`, `relatives_manifest.tsv`, `phylo_report.md`, and `logs/`.
