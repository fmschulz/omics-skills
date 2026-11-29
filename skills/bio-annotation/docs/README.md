# Bio-Annotation Tool Choice

**Last verified:** 2026-11-28
**Tool version/release checked:** pyhmmer / Pfam 39.0; DIAMOND v2.2.8; MMseqs2 18-8cc5c (`--gpu` for CUDA); eggNOG-mapper v2.1.15 (eggNOG 5.0.2; v3.0.0-beta6 pre-release noted); Bakta v6.0 light/full; InterProScan 6.0.3.0 / InterPro 111.0 (and 5.78-109.0); TaxonKit v0.20.0; Phold v1.3.0; Baktfold v0.4.0 (preprint); DeepKOALA (2026, standalone beta)
**Official docs/manual:** https://pyhmmer.readthedocs.io/ ; https://github.com/bbuchfink/diamond/wiki ; https://github.com/soedinglab/MMseqs2/wiki ; https://github.com/eggnogdb/eggnog-mapper ; https://github.com/oschwengers/bakta ; https://interproscan6.readthedocs.io/stable/ ; https://bioinf.shenwei.me/taxonkit/usage/
**Release/source:** https://github.com/bbuchfink/diamond/releases/tag/v2.2.8 ; https://github.com/eggnogdb/eggnog-mapper/releases/tag/v3.0.0-beta6 ; https://github.com/ebi-pf-team/interproscan6/releases/tag/6.0.3.0 ; https://github.com/shenwei356/taxonkit/releases/tag/v0.20.0

Tool selection, HPC vs workstation settings, and pitfalls for protein functional annotation and homology-based taxonomy. Check databases first with `check_databases.py --stage annotation`.

## Tool choice

| Task | Default | Alternative / notes |
| --- | --- | --- |
| HMM domains & marker families | **pyhmmer** (Pfam 39.0 + playbook HMMs; fixed `Z` on split targets) | HMMER CLI only when an upstream tool requires it |
| Orthology & function (GO, COG, KEGG) | **eggNOG-mapper v2** on eggNOG 5.0.2 | v3 beta targets eggNOG 7 with breaking flags; pin only on purpose |
| Homology search & taxonomy | **DIAMOND** against clustered nr (CPU) + **TaxonKit v0.20+** (`lca -s ";"`) | **MMseqs2-GPU** (`--gpu`) on CUDA Turing+ nodes |
| Bacterial genome end-to-end | **Bakta** (high-quality bacteria & plasmids only; light 3.9 GB / full 84 GB) | **PGAP** (archaea & fragmented bacterial MAGs) or **Prokka** `--kingdom Archaea` |
| Deep domain signatures | **InterProScan 6** (Nextflow; `--no-matches-api` offline) | Focal sets on workstations; full proteomes on HPC |
| Hypothetical proteins & KOs (optional) | **Phold** (phage, *NAR* 2026) | **Baktfold** (bacterial hypotheticals, preprint); **DeepKOALA** (KO test option vs eggNOG-mapper) |

## pyhmmer (domains and marker families)

`pyhmmer` binds HMMER 3.4 natively in Python (Larralde and Zeller (2023) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btad214). When splitting protein targets into chunks, pass `Z` equal to the **whole** target protein count so E-values stay invariant across chunks (Pfam gathering cutoffs `bit_cutoffs="gathering"` are bitscores and do not depend on `Z`).

## Sequence search backends (DIAMOND & MMseqs2-GPU)

- **DIAMOND** (Buchfink et al. (2021) *Nature Methods* https://doi.org/10.1038/s41592-021-01101-x): Prefer clustered nr (`clusterednr`) over full nr. `staxids` requires a database built with `--taxonmap` and `--taxonnodes`. `--memory-limit` applies only to `cluster`/`linclust`; tune `--block-size` / `--index-chunks` for `blastp`/`blastx`. Tabular output has no header.
- **MMseqs2-GPU** (Kallenborn et al. (2025) *Nature Methods* https://doi.org/10.1038/s41592-025-02819-8): Use `mmseqs easy-search --gpu` or `easy-taxonomy --gpu` on NVIDIA Turing+ GPUs (also replaces JackHMMER for iterative profile searches).

```bash
diamond blastp --query proteins.faa --db "$BIO_DB_ROOT/diamond/clusterednr.dmnd" \
  --out results.tsv --outfmt 6 qseqid sseqid staxids evalue bitscore \
  --threads $THREADS --sensitive
```

## eggNOG-mapper v2 & Bakta

- **eggNOG-mapper v2** (Cantalapiedra et al. (2021) *Molecular Biology and Evolution* https://doi.org/10.1093/molbev/msab293): Stay on `eggnog-mapper>=2.1.13,<3` with eggNOG 5.0.2 (`eggnog.db` 39 GB + `eggnog_proteins.dmnd` 8.7 GB). Omit `--dbmem` unless `>=128 GB` RAM is allocated (OOMs at 32-64 GB).
- **eggNOG 7 note:** eggNOG 7 is published (Hernández-Plaza et al. (2025) *Nucleic Acids Research* https://doi.org/10.1093/nar/gkaf1249), while `eggnog-mapper v3.0.0-beta6` changes CLI flags and output columns; pin it only on purpose.
- **Bakta** (Schwengers et al. (2021) *Microbial Genomics* https://doi.org/10.1099/mgen.0.000685): Designed for **bacteria and plasmids only** — do not run on archaea. Use `db-light` (3.9 GB) on workstations and `db` full (84 GB) on HPC when needed.
- **Prokaryotic annotation benchmark:** Across 156,033 genomes, Bakta led on high-quality bacterial genomes while PGAP led on archaea and fragmented/contaminated MAGs (Jundzill et al. (2026) *Genome Biology* https://doi.org/10.1186/s13059-026-04262-0).

```bash
emapper.py -i proteins.faa -o annotation --data_dir "$BIO_DB_ROOT/eggnog" \
  --sensmode very-sensitive --report_orthologs --cpu $THREADS
bakta --db "$BIO_DB_ROOT/bakta/db-light" --threads $THREADS --output bakta_out genome.fna
```

## InterProScan 6 (and privacy gate)

InterProScan 6 is ~2x faster than InterProScan 5 (Blum et al. (2026) *Bioinformatics Advances* https://doi.org/10.1093/bioadv/vbag141; Jones et al. (2014) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btu031) and requires Nextflow `>=25.10` + container runtime.

- **Approval gate:** InterProScan 6's Matches API is on by default and sends protein MD5 hashes to EBI (similarly InterProScan 5 without `-dp`). Always pass **`--no-matches-api`** (or `-dp` in v5) unless the user explicitly approves external lookup. Pin `-r` (e.g., `6.0.3.0`) and `--interpro` (e.g., `111.0`). Input sequences must be `>=15 aa` with no `*`.

```bash
nextflow run ebi-pf-team/interproscan6 -r 6.0.3.0 -profile singularity \
  --input focal_proteins.faa --datadir "$BIO_DB_ROOT/interpro" --interpro 111.0 \
  --no-matches-api --cpus $THREADS
```

## Optional hypothetical-protein & KO tools

- **Phold** (*NAR* 2026 https://doi.org/10.1093/nar/gkaf1448): ProstT5 3Di + Foldseek for phage hypotheticals (see `bio-viromics`).
- **Baktfold** (Bouras et al. (2026) *bioRxiv* https://doi.org/10.64898/2026.03.31.715528, preprint): ProstT5 3Di + Foldseek for bacterial hypotheticals left unannotated by Bakta/eggNOG-mapper. Remember 3Di hits are not 3D structure alignments.
- **DeepKOALA** (Yu et al. (2026) *Briefings in Bioinformatics* https://doi.org/10.1093/bib/bbag445): Optional fast deep-learning KO assignment; test standalone beta locally against eggNOG-mapper KOs on a subset before adopting (GenomeNet web server uploads sequences and requires user approval).

## TaxonKit v0.20+ (multi-taxid LCA fix)

Use TaxonKit `>=0.20.0` (Shen and Ren (2021) *Journal of Genetics and Genomics* https://doi.org/10.1016/j.jgg.2021.03.006) for the March 2025 NCBI rank update (`domain` / `realm`).

- **Critical multi-taxid fix:** DIAMOND `staxids` joins multiple taxids with `;` (`562;622`). Feeding that straight into `taxonkit lineage` prints a warning and leaves the row blank while exiting 0. Always pipe through **`taxonkit lca -s ";"`** first! Count missing-taxid stderr warnings.

```bash
cut -f3 results.tsv | taxonkit lca -s ";" -j $THREADS | cut -f2 \
  | taxonkit lineage -n -r -j $THREADS \
  | taxonkit reformat2 -j $THREADS \
    -f "{domain|acellular root|superkingdom};{phylum};{class};{order};{family};{genus};{species}" \
  | paste results.tsv - > results_with_taxonomy.tsv
```
