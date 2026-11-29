# Binning and bin QC

**Last verified:** 2026-11-28
**Tool version/release checked:** QuickBin / BBTools `bryce911/bbtools:40.05` (primary internal binner; fixes 39.85 BAM read-loading bug); CheckM2 v1.1.0; CoverM v0.8.0; EukCC v2.2.0 (`eukcc2_db_ver_1.2`); GUNC v1.1.1 (`progenomes_3`); MetaBAT2 v2.18; SemiBin2 v2.6.0; COMEBin (literature checked)
**Official docs/manual:** https://bbmap.org/tools/quickbin ; https://github.com/chklovski/CheckM2 ; https://eukcc.readthedocs.io/en/latest/ ; https://grp-bork.embl-community.io/gunc/ ; https://github.com/wwood/CoverM ; https://github.com/BigDataBiology/SemiBin ; https://github.com/ziyewang/COMEBin ; https://bitbucket.org/berkeleylab/metabat
**Release/source:** https://hub.docker.com/r/bryce911/bbtools/tags ; https://github.com/bbushnell/BBTools ; https://github.com/chklovski/CheckM2/releases/tag/1.1.0 ; https://github.com/EBI-Metagenomics/EukCC ; https://github.com/grp-bork/gunc/releases/tag/v1.1.1 ; https://github.com/wwood/CoverM/releases/tag/v0.8.0 ; https://github.com/BigDataBiology/SemiBin/releases/tag/v2.6.0

Read the shared rules in [../SKILL.md](../SKILL.md) first. They cover domain routing, hypotheses, failures, environment, threads, and the scheduler. Check databases first with `check_databases.py --stage binning` ([databases.md](databases.md)).

## Use when

Bin metagenomic contigs and score bin completeness, contamination, and chimerism. Inputs: `contigs.fasta`, sorted indexed BAMs of each sample's reads on that assembly ([reads-qc-mapping.md](reads-qc-mapping.md)), and `results/taxonomy/domain_routing.tsv`. Run QuickBin from `bryce911/bbtools:40.05` ([quickbin.md](quickbin.md)).

## Tool choice

| Case | Default | Alternative |
| --- | --- | --- |
| Bin short-read or long-read assemblies | **QuickBin** (`bryce911/bbtools:40.05`, internal primary tool) | **SemiBin2** (CUDA GPU / multi-sample) or **COMEBin** when maximizing recovery over speed; **MetaBAT2** only to reproduce a prior pipeline |
| Per-contig depth | `coverm contig` | `jgi_summarize_bam_contig_depths` for MetaBAT2 |
| Bacterial and archaeal bin QC | **CheckM2** (`--lowmem` on RAM-limited hosts), plus **GUNC** for chimerism | — |
| Eukaryotic bin QC | **EukCC** (`eukcc2_db_ver_1.2`) | **compleasm** for single eukaryotic genome assemblies (not bins) |
| Bin taxonomy | **GTDB-Tk** (HPC) or **QuickClade** `40.05` + marker trees (workstation); **EukCC** `ncbi_lng` for eukaryotes | — |
| Viral or virus-like bins | Leave MAG QC; send to `bio-viromics` (**GVClass** for giant viruses, **vConTACT3** for phages) | — |

## Rules a model would not guess

- **QuickBin (`40.05`) is our primary internal binner** (Bushnell and Villada (2026) *Communications Biology* https://doi.org/10.1038/s42003-026-10782-z). Always use tag **`40.05`** (or newer): BBTools `39.85` had a BAM read-loading bug (`Loaded 2 files and 0 reads` vs `431,597 reads` in `40.05`). Pass `clade=f` whenever using `report=` so QuickBin does not send k-mer spectra to a remote server. Use `xstrict` with multiple samples (3-10 optimal) and `strict` with a single sample; contigs under 2,500 bp do not seed bins.
- **Higher-compute alternatives:** Independent benchmarks rank **SemiBin2** and **COMEBin** highest at higher compute cost (Pan et al. (2023) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btad209 ; Wang et al. (2024) *Nature Communications* https://doi.org/10.1038/s41467-023-44290-z ; Yazhini et al. (2025) *Briefings in Bioinformatics* https://doi.org/10.1093/bib/bbaf617 ; Kim et al. (2026) *Nature Communications* https://doi.org/10.1038/s41467-026-71521-w). Neither benchmark includes QuickBin. Run SemiBin2 or COMEBin as an additional binner when maximizing MAG yield matters more than runtime. Note that bin refinement benchmarks disagree (MAG-E found refinement can lower quality while Kim et al. found multi-binner refinement adds >30% HQ MAGs); do not refine blindly without checking quality metrics before and after.
- **Multi-line bin routing before QC:** Run **QuickClade** `40.05` (with offline `ref=`), **Tiara** (for eukaryotic signal), and **geNomad** on contigs/bins before deciding between CheckM2, EukCC, and `bio-viromics` (`tracking-taxonomy-updates`). A low prokaryotic coding density (`<0.85` via Pyrodigal or CheckM2 `Coding_Density`) is a strong screen for non-prokaryotic / eukaryotic bins. Mixed-domain bins route to `manual_review` with per-contig evidence.
- **CheckM2 traps:**
  - `checkm2 predict -x` defaults to `.fna`: pass `-x .fa` for `.fa` bins.
  - CheckM2 v1.1.0 requires the DIAMOND v3 database (Zenodo `14897628`); do not compare directly against v1.0.x runs.
  - On newer Linux kernels/glibc where TensorFlow fails with `cannot enable executable stack as shared object requires`, patch the shared object once in the pixi env: `patchelf --clear-execstack <env>/lib/python*/site-packages/tensorflow/python/_pywrap_tensorflow_internal.so`.
  - Pass `--lowmem` on RAM-limited workstations/laptops.
  - Always pair CheckM2 with **GUNC** on final prokaryotic bins (CheckM2 can overestimate completeness on chimeric bins).
- **EukCC traps:** `eukcc folder` silently skips files whose suffix does not match `--suffix` (default `.fa`). EukCC keeps the filename suffix in its `bin` column while CheckM2/GUNC/GTDB-Tk drop it — strip `.fasta`/`.fna`/`.fa` before joining. Bins failing marker-support cutoffs go to tab-separated `bad_quality.csv`; include them in `bin_metrics.tsv`.
- **GUNC traps:** Run on prokaryotic bins only (never eukaryotic bins). Requires v1.1.0+ for `progenomes_3` / `gtdb_214`; set `--file_suffix` if not `.fa`; record the database name.
- **GTDB-Tk traps:** Concatenate `bac120` and `ar53` summaries under one header. On workstations without ~140 GB RAM, use QuickClade + `skani` or marker-gene trees instead of GTDB-Tk and record the limitation.
- **SemiBin2 traps:** Pass `--sequencing-type long_read` for long reads, `--environment global` when no habitat model fits, and explicit `-p $THREADS` (`-p 0` grabs every CPU).

## Commands

```bash
# Depth per contig (sorted BAMs; use -m metabat only for MetaBAT2)
coverm contig --bam-files $BAMS -m mean variance -t $THREADS -o $OUT/coverage.tsv

# Primary binning with QuickBin (BBTools 40.05; Podman: add --userns=keep-id)
mkdir -p $OUT/bins
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work \
  bryce911/bbtools:40.05 \
  quickbin.sh -Xmx${MEM_GB}g in=$CONTIGS out=$OUT/bins/bin%.fa \
    reads=s1.bam,s2.bam,s3.bam threads=$THREADS xstrict clade=f covout=$OUT/bins/coverage.txt

# Higher-compute GPU/multi-sample alternative
SemiBin2 single_easy_bin -i $CONTIGS -b $BAM --environment global -o $OUT/semibin -p $THREADS

# Prokaryotic bin QC (directory built from routing table; do not move originals)
checkm2 predict --input $PROK_BINS -x .fa --output-directory $OUT/checkm2 \
  --database_path "$BIO_DB_ROOT/checkm2/CheckM2_database/uniref100.KO.1.dmnd" -t $THREADS
gunc run --input_dir $PROK_BINS --file_suffix .fa \
  --db_file "$BIO_DB_ROOT/gunc/gunc_db/gunc_db_progenomes3.dmnd" \
  --out_dir $OUT/gunc --threads $THREADS --detailed_output

# Eukaryotic bin QC
eukcc folder $EUK_BINS --out $OUT/eukcc --db "$BIO_DB_ROOT/eukcc/eukcc2_db_ver_1.2" \
  --threads $THREADS --suffix .fa
```

## QC gates to record

- Completeness, contamination, and GUNC chimerism against project thresholds (report unmet thresholds as results).
- `check_databases.py --stage binning` passes before running QC.
- Multi-line triage (QuickClade `40.05` + Tiara + geNomad) exists before QC routing.
- Prokaryotic bins carry GTDB-Tk taxonomy (HPC) or documented QuickClade/marker placement (workstation).
- Viral bins route to `bio-viromics`; mixed-domain bins are flagged with per-contig evidence.
- `bin_metrics.tsv` covers every routed bin, including viral, bad-quality EukCC, and `manual_review` rows.

## Outputs

Under `<run>/binning/`:
- `bins/`: QuickBin (or SemiBin2/COMEBin) FASTAs.
- `bin_metrics.tsv`: `bin_id`, `domain_route`, `completeness`, `contamination`, `qc_tool`, `gunc_pass`, `gunc_css`, `taxonomy`, `taxonomy_tool`, `review_flag`.
- `gtdbtk_taxonomy.tsv`: `bin_id`, `classification`, `tool` (when GTDB-Tk runs).
- `bin_qc_report.json` and `logs/`.
