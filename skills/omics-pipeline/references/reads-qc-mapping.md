# Reads QC, profiling and mapping

**Last verified:** 2026-11-28
**Tool version/release checked:** fastp v1.4.0; chopper v0.15.0; Porechop_ABI v0.5.0 / container 0.5.1; Filtlong v0.3.1; sylph v1.0.0 (docs read); strobealign v0.20.0 (docs read); bwa-mem2 2.3; minimap2 v2.31; samtools 1.25; BBTools `bryce911/bbtools:40.05` (BBDuk and BBMap verified on tag 40.05)
**Official docs/manual:** https://bbmap.org/tools/bbduk ; https://bbmap.org/docs.html ; https://github.com/OpenGene/fastp ; https://github.com/wdecoster/chopper ; https://github.com/bonsai-team/Porechop_ABI ; https://github.com/rrwick/Filtlong/tree/v0.3.1#full-usage ; https://sylph-docs.github.io/ ; https://github.com/ksahlin/strobealign ; https://lh3.github.io/minimap2/minimap2.html ; https://github.com/nanoporetech/dorado
**Release/source:** https://hub.docker.com/r/bryce911/bbtools/tags ; https://github.com/OpenGene/fastp/releases ; https://github.com/wdecoster/chopper/releases ; https://github.com/bonsai-team/Porechop_ABI/tags ; https://github.com/rrwick/Filtlong/releases/tag/v0.3.1 ; https://github.com/bluenote-1577/sylph/releases ; https://github.com/ksahlin/strobealign/releases/tag/v0.20.0 ; https://github.com/lh3/minimap2/releases/tag/v2.31

Shared rules (large ONT reads, environment, threads, scheduler) are in [../SKILL.md](../SKILL.md). This page holds only the defaults and traps of this stage.

## Use when

Raw FASTQ needs adapter, quality, or contaminant handling, a pre-assembly read profile, or mapping and coverage. Inputs per sample: a read type (`paired_short`, `single_short`, or `long`), the read files, and an optional reference. No reference means no mapping, which is not a failure.

## Tool choice

| Case | Default | Use the alternative when |
| --- | --- | --- |
| Short-read QC and trimming | `fastp`, default adapter and quality trimming | k-mer contaminant, spike-in, or host removal: BBDuk (`40.05`) |
| Long-read QC from signal or BAM | Dorado trimming at basecalling or demultiplexing | — |
| Long-read QC from FASTQ only | `porechop_abi -abi`, then `chopper` | full-length cDNA: `Pychopper`; `filtlong` only when losing small plasmids is acceptable |
| Pre-assembly read profile | `sylph profile` on GlobDB r232 (`c1000` workstation, `c200` HPC) | — |
| Short-read mapping | `strobealign` piped into `samtools sort` (BAM) | BBTools-native work: BBMap (`40.05`); legacy/GPU HPC: `bwa-mem2` or Parabricks `fq2bam` |
| Long-read mapping | `minimap2 -ax map-ont` | HiFi: `map-hifi`; PacBio CLR: `map-pb`; GPU: Parabricks `minimap2` |

## Rules a model would not guess

- **BBTools 40.05 container:** Run BBTools from `bryce911/bbtools:40.05` (with explicit `threads=` and `-Xmx`). Without `-Xmx`, `bbmap.sh` reserved a 65 GB heap on a 247 GB host. BBDuk finds bundled references by short name (`ref=adapters`, `ref=phix`); `ref=adapters.fa` looks in `$PWD` and fails.
- **Long-read order (`Porechop_ABI` -> `chopper`):** `-abi` infers adapters from reads and adds them to Porechop's list (Bonenfant et al. (2023) *Bioinformatics Advances* https://doi.org/10.1093/bioadv/vbac085 ; benchmark on bacterial isolates where `Porechop_ABI` + `chopper` ranked highest while `Filtlong` dropped small plasmids: Furqon et al. (2026) *bioRxiv* https://doi.org/10.64898/2026.10.12.758701, preprint).
- **Porechop_ABI memory scaling:** `Porechop_ABI` loads reads into Python memory. On large datasets, sample ~40,000 reads once with `-abi -go`, convert adapters to a custom adapter file, and trim chunks with `-cap` so every part uses the same adapter set.
- **chopper & Filtlong traps:** `chopper` reads compressed FASTQ or uBAM from `-i` and writes plain FASTQ to stdout (`| gzip`). `filtlong` stops with `Error: no thresholds set` if none of `--min_length`, `--keep_percent`, or `--target_bases` is set (leaving an empty redirect file), is single-threaded, and since v0.3.0 uses `--short_1` / `--short_2`.
- **Pre-assembly `sylph` profiling:** `sylph profile` (Shaw and Yu (2025) *Nature Biotechnology* https://doi.org/10.1038/s41587-024-02412-y) estimates species-level presence and ANI quickly (~5 GB RAM on GTDB-R232; GlobDB r232 `c1000` is 8.1 GB; Speth et al. (2025) *Bioinformatics Advances* https://doi.org/10.1093/bioadv/vbaf280). Use it to plan downstream databases and reference sets; taxa absent from the database go unseen.
- **`strobealign` mapping and `--aemb`:** `strobealign` (Sahlin (2022) *Genome Biology* https://doi.org/10.1186/s13059-022-02831-7; multi-context seeds: Tolstoganov et al. (2026) *Genome Biology* https://doi.org/10.1186/s13059-026-04017-x) writes SAM to stdout — pipe straight into `samtools sort` and index the BAM (`QuickBin` reads BAM). `strobealign --aemb` writes per-contig abundance without alignments (88-96% faster than Bowtie2/BWA; Pan et al. (2025) *bioRxiv* https://doi.org/10.1101/2025.07.30.667338, preprint) — use it only for `SemiBin2` (`>=5` samples on split contigs), never for `QuickBin`.
- **cDNA / Pychopper:** `Pychopper` can write plain FASTQ under a `.gz` name; check magic bytes before `gzip -t`. For eukaryotic ONT cDNA evidence, orient with `Pychopper`, map splice-aware (`minimap2 -ax splice`) to each candidate draft genome, keep the full per-genome mapped-fraction table, and summarize in `gene_calling_evidence.tsv` (`sample_id`, `evidence_type`, `genome_id`, `path`, `notes`).
- **GPU mapping:** Run Parabricks only on GPU nodes and validate against CPU mapping on a subset first.

## Commands

```bash
# Short reads, paired (single-end: drop --in2/--out2, output reads.fastq)
fastp --thread $THREADS --in1 $R1 --in2 $R2 --out1 $OUT/reads_R1.fastq --out2 $OUT/reads_R2.fastq \
  --json $OUT/fastp.json --html $OUT/fastp.html

# BBTools 40.05 container (Podman: add --userns=keep-id)
bbtools() { docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/work -w /work bryce911/bbtools:40.05 "$@"; }
bbtools bbduk.sh -Xmx4g threads=$THREADS in1=$R1 in2=$R2 out1=c1.fq out2=c2.fq ref=adapters \
  ktrim=r k=23 mink=11 hdist=1 qtrim=rl trimq=20 minlength=50 tpe tbo
bbtools bbduk.sh -Xmx4g threads=$THREADS in=r.fq out=f.fq ref=phix k=31 hdist=1

# Long reads (FASTQ-only path)
porechop_abi -abi -i raw.fastq.gz -o $OUT/trimmed.fastq.gz -t $THREADS
chopper --threads $THREADS --quality 10 --minlength 1000 -i $OUT/trimmed.fastq.gz | gzip > $OUT/reads.fastq.gz
# filtlong --min_length $MIN_LENGTH $LONG > $OUT/reads.fastq   # only when plasmid loss is acceptable

# Pre-assembly read profile (optional; long/single-end reads use -r)
sylph profile "$BIO_DB_ROOT/globdb_r232/globdb_r232_sylph_c1000.syldb" \
  -1 $OUT/reads_R1.fastq -2 $OUT/reads_R2.fastq -t $THREADS > $OUT/sylph_profile.tsv

# Mapping to sorted, indexed BAM (only for rows with a reference)
strobealign -t $THREADS $REF $OUT/reads_R1.fastq $OUT/reads_R2.fastq \
  | samtools sort -@ 2 -o $OUT/mapped.bam
minimap2 -t $THREADS -ax map-ont $REF $OUT/reads.fastq.gz \
  | samtools sort -@ 2 -o $OUT/mapped.bam
samtools index $OUT/mapped.bam && samtools coverage $OUT/mapped.bam > $OUT/coverage.tsv
```

## QC gates to record

- Post-QC read counts against raw counts (`fastp.json` or `seqkit stats`).
- `sylph_profile.tsv` groups and depth (when run) to guide database selection.
- Mapping rate (for rows with a reference): project cutoff, observed rate, and pass/fail.
- Long-read QC: where trimming happened (basecaller, `Porechop_ABI` + `chopper`, `Filtlong`, or `Pychopper`) and exact cutoffs.
- Reused outputs pass a light content check (`seqkit stats`, header sniff, or gzip magic).

## Outputs

Under `<run>/reads-qc-mapping/`:
- `<sample_id>/`: `reads_R1.fastq` and `reads_R2.fastq` (or `reads.fastq.gz`), `fastp.json`, `fastp.html`, optional `sylph_profile.tsv`, `mapped.bam` + `.bai`, `coverage.tsv`, and `qc.done` / `mapping.done`.
- `mapping_stats.tsv`: `sample_id`, `mapping_status` (`completed`, `reused`, `failed`, or `not_requested`), `reference`.
- `run_manifest.json`: commands run and step status, including after failure.
