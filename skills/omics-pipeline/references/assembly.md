# Assembly and assembly QC

**Last verified:** 2026-11-28
**Tool version/release checked:** SPAdes v4.3.0; MEGAHIT v1.2.9 (docs checked); Flye v2.9.6; Autocycler v0.8.0 (with Raven 1.8.3 for `helper`); QUAST v5.3.0; metaMDBG v1.4 (includes `nanoMDBG` `--in-ont`); myloasm v0.7.0 (release notes checked)
**Official docs/manual:** https://github.com/ablab/spades#manual ; https://github.com/voutcn/megahit ; https://github.com/fenderglass/Flye/blob/2.9.6/docs/USAGE.md ; https://github.com/rrwick/Autocycler/wiki ; http://quast.sourceforge.net/docs/manual.html ; https://github.com/GaetanBenoitDev/metaMDBG ; https://github.com/bluenote-1577/myloasm
**Release/source:** https://github.com/ablab/spades/releases/tag/v4.3.0 ; https://github.com/voutcn/megahit/releases ; https://github.com/mikolmogorov/Flye/releases/tag/v2.9.6 ; https://github.com/rrwick/Autocycler/releases/tag/v0.8.0 ; https://github.com/ablab/quast/releases/tag/quast_5.3.0 ; https://github.com/GaetanBenoitDev/metaMDBG/releases ; https://github.com/bluenote-1577/myloasm/releases

Shared rules (large ONT reads, `.tmp` then `mv`, environment, threads, scheduler, failure handling) are in [../SKILL.md](../SKILL.md). This page holds only the defaults and traps of this stage.

## Use when

QC-passed reads need turning into contigs, with contiguity metrics. Per sample you need: a mode (`short_isolate`, `long_isolate`, `short_metagenome`, `long_metagenome`, or `hifi_metagenome`), the read files, QC pass status ([reads-qc-mapping.md](reads-qc-mapping.md)), and for long reads the platform (`ont`, `pacbio-clr`, or `pacbio-hifi`).

## Tool choice

| Case | Default | Use the alternative when |
| --- | --- | --- |
| Illumina isolate | `spades.py --isolate` | hybrid with long reads: SPAdes `--pacbio` or `--nanopore`, or Flye plus short-read polishing |
| Illumina metagenome | `metaspades.py` (HPC/accuracy) or `megahit` (fast/low-RAM workstation) | `metaspades.py --frugal` when RAM is tight on SPAdes v4.3.0+ |
| ONT or PacBio CLR isolate | Flye (`flye`) | complete bacterial consensus from several independent assemblies: **Autocycler** ([autocycler.md](autocycler.md)) |
| PacBio HiFi isolate | `flye --pacbio-hifi` | same Autocycler case |
| ONT R10.4+ metagenome | **nanoMDBG** (`metaMDBG asm --in-ont`) or **myloasm** (strain-resolved) | **metaFlye** (`flye --meta`) as fallback/comparator or for older ONT/CLR error profiles |
| HiFi metagenome | **metaMDBG** (`metaMDBG asm --in-hifi`) | **myloasm** for strain-resolved assemblies; **metaFlye** as comparator |

## Rules a model would not guess

- **Modern long-read metagenome assemblers:**
  - `metaMDBG` recovered up to twice as many circularized high-quality MAGs as `metaFlye` on HiFi data (Benoit et al. (2024) *Nature Biotechnology* https://doi.org/10.1038/s41587-023-01983-6).
  - `nanoMDBG` (`metaMDBG asm --in-ont`) targets ONT R10.4+ simplex reads and reconstructed up to twice as many high-quality MAGs as `metaFlye` with roughly one-third the CPU time and RAM in its authors' benchmark (Benoit et al. (2026) *Nature Communications* https://doi.org/10.1038/s41467-026-69760-y).
  - `myloasm` targets modern long-read metagenomes with high strain resolution (Shaw et al. (2026) *Nature Biotechnology* https://doi.org/10.1038/s41587-026-03053-z).
  - Keep `metaFlye` (`flye --meta`) as fallback for older ONT (`R9`), PacBio CLR, or when a minimizer-space assembly fails.
- **Short-read metagenome tradeoff:** `metaSPAdes` generally gives higher recall/contiguity on HPC; `MEGAHIT` runs much faster and in far less RAM on workstations/laptops (with lower recall on some datasets; Coleman et al. (2026) *bioRxiv* https://doi.org/10.64898/2026.04.06.712906, preprint). Pass `--memory` (bytes or fraction) to `megahit` and `-m` (GB) to `metaspades.py` on shared or RAM-capped hosts.
- **Flye chemistry & directory traps:** Map `read_platform` cleanly: `ont` -> `--nano-hq` (for Q20+ R10.4+) or `--nano-raw` (older), `pacbio-clr` -> `--pacbio-raw`, `pacbio-hifi` -> `--pacbio-hifi`. Flye creates only the final directory level of `--out-dir` and fails if its parent does not exist (`mkdir -p $OUT` first). Check free disk first (Flye needs ~50-100x input size). On interruption, inspect `flye.log` and resume in place with `--resume` or `--resume-from`; SPAdes resumes with `--continue`; MEGAHIT resumes with `--continue`.
- **Normalize output names:** SPAdes -> `scaffolds.fasta` (not `contigs.fasta`); MEGAHIT -> `final.contigs.fa`; Flye -> `assembly.fasta`; metaMDBG/nanoMDBG -> `contigs.fasta.gz` (decompress); myloasm -> `assembly_primary.fa`. Copy/decompress via `.tmp` to one non-empty `$OUT/contigs.fasta` per sample before QC or routing.
- **Autocycler:** Clonal bacterial isolates only (Wick et al. (2025) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btaf474); never run on metagenomes. Record every input assembler run.
- **QUAST Python 3.12+:** QUAST 5.3.0 imports `distutils`; ensure `setuptools` is present in the environment. Pass `--max-ref-number 0` to `metaquast.py` to stop it from downloading SILVA/NCBI references.
- Run domain routing (shared rule 1: QuickClade `40.05` + Tiara + geNomad) on every `contigs.fasta` before downstream stages.

## Commands

```bash
mkdir -p $OUT
# short_isolate (source: $OUT/assembler/scaffolds.fasta)
spades.py --isolate -1 $R1 -2 $R2 -t $THREADS -m $MEM_GB -o $OUT/assembler
# short_metagenome: HPC (metaSPAdes) or fast/low-RAM (MEGAHIT)
metaspades.py -1 $R1 -2 $R2 -t $THREADS -m $MEM_GB -o $OUT/assembler
megahit -1 $R1 -2 $R2 -t $THREADS --memory 0.8 -o $OUT/assembler   # source: final.contigs.fa

# long_isolate (source: assembly.fasta)
flye $FLAG $READS --threads $THREADS --out-dir $OUT/assembler
# long_metagenome (ONT R10.4+: nanoMDBG or myloasm; fallback: metaFlye)
metaMDBG asm --in-ont $READS --threads $THREADS --out-dir $OUT/assembler
# myloasm $READS -o $OUT/assembler -t $THREADS                     # source: assembly_primary.fa
# flye $FLAG $READS --threads $THREADS --out-dir $OUT/assembler --meta
# hifi_metagenome (source: contigs.fasta.gz)
metaMDBG asm --in-hifi $READS --threads $THREADS --out-dir $OUT/assembler

# Normalize to one contigs.fasta per sample via .tmp
cp $OUT/assembler/scaffolds.fasta $OUT/contigs.fasta.tmp           # SPAdes (or final.contigs.fa / assembly.fasta)
# gzip -dc $OUT/assembler/contigs.fasta.gz > $OUT/contigs.fasta.tmp  # metaMDBG / nanoMDBG
mv $OUT/contigs.fasta.tmp $OUT/contigs.fasta

# QC: isolates vs metagenomes
quast.py $OUT/contigs.fasta -t $THREADS -o $OUT/quast
metaquast.py $OUT/contigs.fasta --max-ref-number 0 -t $THREADS -o $OUT/quast
```

## QC gates to record

- Every assembler output is normalized to a non-empty per-sample `contigs.fasta` before QC or routing.
- Per sample from `quast/report.tsv`: contig count, total length, N50, and largest contig against project thresholds (report unmet thresholds as results).
- Free disk was checked before assembly; exact assembler version, thread count, and RAM ceiling are recorded.
- For Autocycler consensus: confirm clonal isolate and record each input assembler.

## Outputs

Under `<run>/assembly/`:
- `<sample_id>/assembler/`: raw assembler output.
- `<sample_id>/contigs.fasta`: normalized assembly.
- `<sample_id>/quast/report.tsv`: QUAST or MetaQUAST metrics.
- `run_manifest.json`: validated rows, commands run, and step status.
