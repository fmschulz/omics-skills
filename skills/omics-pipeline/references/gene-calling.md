# Gene calling, eukaryotic completeness, and ncRNA census

**Last verified:** 2026-11-28
**Tool version/release checked:** Pyrodigal v3.7.1; pyrodigal-gv v0.3.2 (prodigal-gv 2.11.0 models); BRAKER v3.0.8; Tiberius v2.0.9 (preprint/README checked); MetaEuk release 7-bba0d80; BRAKER4 v0.6.0-beta (opt-in beta only); compleasm v0.2.6; Infernal v1.1.5 / Rfam 15.1; tRNAscan-SE v2.0.13
**Official docs/manual:** https://pyrodigal.readthedocs.io/en/stable/ ; https://github.com/althonos/pyrodigal-gv#readme ; https://github.com/Gaius-Augustus/BRAKER ; https://github.com/Gaius-Augustus/Tiberius ; https://github.com/soedinglab/metaeuk ; https://github.com/huangnengCSU/compleasm ; http://eddylab.org/infernal/Userguide.pdf ; http://lowelab.ucsc.edu/tRNAscan-SE/
**Release/source:** https://github.com/althonos/pyrodigal/releases/tag/v3.7.1 ; https://github.com/althonos/pyrodigal-gv/releases/tag/v0.3.2 ; https://github.com/Gaius-Augustus/BRAKER/releases/tag/v3.0.8 ; https://github.com/Gaius-Augustus/Tiberius/releases ; https://github.com/soedinglab/metaeuk/releases ; https://github.com/huangnengCSU/compleasm/releases ; https://github.com/EddyRivasLab/infernal ; https://github.com/UCSC-LoweLab/tRNAscan-SE/releases/tag/v2.0.13

Read the shared rules in [../SKILL.md](../SKILL.md) first. They cover domain routing, hypotheses, failures, environment, threads, and the scheduler.

## Use when

Call CDS in prokaryotic, viral, or eukaryotic assemblies, score single eukaryotic genome completeness, and count tRNA and rRNA genes before annotation. Inputs: one FASTA per assembly, its domain (`bacteria`, `archaea`, `virus`, `eukaryota`) from `results/taxonomy/domain_routing.tsv`, and for prokaryotes the mode (`single` for an isolate, `metagenome` for MAGs, short contigs, or mixed input).

## Tool choice

| Case | Default | Alternative |
| --- | --- | --- |
| Bacteria, archaea | **Pyrodigal** | — |
| Viruses, including giant and alternative-code viruses | **pyrodigal-gv** (`-p meta`, [pyrodigal-gv.md](pyrodigal-gv.md)) | Standalone `prodigal-gv` 2.11.0 (`-p meta`) when results must match **ViroSync** |
| Eukaryotes, HPC with RNA-seq / protein evidence | **BRAKER3** (`braker.pl`) | **BRAKER4** (`v0.6.0-beta`) only as an opt-in beta pinned by commit + Snakefile SHA-256 |
| Eukaryotes, GPU (`>=8 GB` NVIDIA), covered clade | **Tiberius** (fast *ab initio*, no extrinsic evidence required) | **Helixer** (NVIDIA/Apple GPU); **BRAKER3** when transcript evidence exists |
| Eukaryotes, CPU or metagenomic contigs / uncovered clade | **MetaEuk** (`easy-predict` with a reference protein set) | — |
| Single eukaryotic assembly completeness | **compleasm** (replaces BUSCO) | **EukCC** for eukaryotic metagenomic bins ([binning.md](binning.md)) |
| tRNA | **tRNAscan-SE** with the domain flag | **ARAGORN** when tmRNA is needed |
| rRNA | **Infernal `cmsearch`** with Rfam models ([infernal.md](infernal.md)) | none (`barrnap` is retired) |

Rfam models by domain:

| Domain | SSU | LSU | 5S | 5.8S |
| --- | --- | --- | --- | --- |
| Bacteria | RF00177 | RF02541 | RF00001 | none |
| Archaea | RF01959 | RF02540 | RF00001 | none |
| Eukaryotes | RF01960 | RF02543 | RF00001 | RF00002 |
| Viruses | no set | no set | no set | no set |

## Rules a model would not guess

- **Pyrodigal:** `single` mode needs at least 20 kbp to train; otherwise use `meta`. `single` mode assumes translation table 11 unless `-g` is passed (on *Mycoplasmoides genitalium*, table 4, default called 995 proteins vs 527 with `-g 4`). `pyrodigal-gv` applies its viral models only in metagenomic mode (Camargo et al. (2024) *ISME Communications* https://doi.org/10.1093/ismeco/ycae079); record whether `pyrodigal-gv` or standalone `prodigal-gv` ran.
- **Eukaryotic callers by evidence & hardware:**
  - **BRAKER3** is the peer-reviewed default when RNA-seq or protein evidence is available on HPC (Gabriel et al. (2024) *Genome Research* https://doi.org/10.1101/gr.278090.123). **BRAKER4** (`v0.6.0-beta`) has no methods paper yet and is opt-in only (if pinned, set `run_ncrna = 0` and bind external paths with `--singularity-args`).
  - **Tiberius** (Gabriel et al. (2024) *bioRxiv* https://doi.org/10.1101/2024.07.21.604459; multi-clade 2026 *bioRxiv* https://doi.org/10.64898/2026.04.24.720536, preprint) ships models for Mammalia, Vertebrates, Insecta, Angiosperms, Fungi, Diatoms, and Chlorophyta (`python tiberius.py --list_cfg`), runs ~80x faster than BRAKER3 on an NVIDIA GPU (`>=8 GB` VRAM), and recommends an unmasked model by default. Fall back to **MetaEuk** for clades without a model or CPU-only hosts.
  - **MetaEuk** (Levy Karin, Mirdita and Söding (2020) *Microbiome* https://doi.org/10.1186/s40168-020-00808-x) predicts genes only where a reference protein matches ("no homolog, no call"): report that limit and the exact reference protein database with gene counts. Pass `--split-memory-limit` (~80% of allocated RAM) because MetaEuk sizes memory to physical host RAM.
  - For eukaryotic drafts with ONT cDNA, build the splice-aware mapping evidence bundle first ([reads-qc-mapping.md](reads-qc-mapping.md)).
- **Eukaryotic completeness:** Use **compleasm** (Huang and Li (2023) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btad595) for single eukaryotic genome assemblies (faster and more accurate than BUSCO). Use **EukCC** for metagenomic bins.
- **tRNAscan-SE:** Defaults to eukaryotic models when no flag is given; always pass `-B`, `-A`, `-E`, or `-G` (general model for viruses). Set `--thread`. Exit 0 with `No tRNAs found.` and a 0-byte output file counts as zero tRNAs; a failed run does not.
- **Infernal `cmsearch`:** Run once per Rfam model at default (`--cut_ga --rfam`) and once relaxed (drop BOTH `--cut_ga` and `--rfam`, because `--rfam` applies strict filters that cost sensitivity; count only `!` rows in `inc`). Always compute `Z_MB` once from the **whole** assembly (`2 * total_bases / 1e6`) and pass `-Z $Z_MB` to every chunk ([infernal.md](infernal.md)). For viruses, write an explicit "not screened" row unless host contamination is suspected.
- An expected marker or RNA class that is absent is a result, never silence. Treat outputs as finished only after exit 0.

## Commands

```bash
# Bacteria, archaea: MODE is single or meta
pyrodigal -i $CONTIGS -o $OUT/genes.gff3 -a $OUT/proteins.faa -d $OUT/cds.fna \
  -f gff -p $MODE -j $THREADS

# Viruses
pyrodigal-gv -i $CONTIGS -o $OUT/genes.gff3 -a $OUT/proteins.faa -d $OUT/cds.fna \
  -f gff -p meta -j $THREADS

# Eukaryotes: HPC with evidence (BRAKER3), GPU ab initio (Tiberius), or CPU/metagenomes (MetaEuk)
braker.pl --genome=$GENOME --prot_seq=$PROT_DB --threads=$THREADS --workingdir=$OUT/braker3
# python tiberius.py --singularity --genome $GENOME --model_cfg $CLADE \
#   --out $OUT/tiberius.gff3 --codingseq $OUT/cds.fna --protseq $OUT/proteins.faa
# metaeuk easy-predict $GENOME $REF_PROTEINS $OUT/metaeuk/preds $OUT/metaeuk/tmp \
#   --threads $THREADS --split-memory-limit "${SPLIT_MEM_GB}G"

# Single eukaryotic genome completeness
compleasm run -a $GENOME -o $OUT/compleasm -l $LINEAGE -t $THREADS

# tRNA: FLAG is -B, -A, -E, or -G
tRNAscan-SE $FLAG -Q --thread $THREADS -o $OUT/trnascan.tsv $CONTIGS

# rRNA: once per Rfam model, default then relaxed, with fixed whole-assembly -Z
MODEL=$(basename "$CM" .cm)
Z_MB=$(awk '!/^>/{n+=length($0)} END{printf "%.3f", 2*n/1e6}' $CONTIGS)
cmsearch --rfam --nohmmonly --cpu $THREADS --cut_ga -Z $Z_MB \
  -o $OUT/$MODEL.default.cmsearch.txt --tblout $OUT/$MODEL.default.tbl $CM $CONTIGS
cmsearch --nohmmonly --cpu $THREADS -Z $Z_MB \
  -o $OUT/$MODEL.relaxed.cmsearch.txt --tblout $OUT/$MODEL.relaxed.tbl $CM $CONTIGS
```

## QC gates to record

- Contigs are non-empty DNA; each assembly has its own output directory and input checksum.
- `ncRNA_census.tsv` records tRNA counts, default and relaxed Rfam rRNA results, `-Z`, Rfam release, explicit zeros, and "not screened" rows for viruses.
- For MetaEuk, report reference protein set and "no homolog, no call" caveat; for Tiberius, record clade model; for BRAKER3, record evidence tracks.
- Gene metrics carry flags for unusual ORFs, gene density, coding fraction, and tRNA/rRNA counts.

## Outputs

Under `<run>/gene-calling/`:
- `<assembly>/`: `genes.gff3`, `proteins.faa`, `cds.fna`, `trnascan.tsv`, `{model}.{default,relaxed}.{tbl,cmsearch.txt}`, optional `compleasm/` or eukaryote caller outputs.
- `ncRNA_census.tsv`: `assembly`, `class`, `tool`, `model`, `threshold`, `count`, `notes`.
- `gene_metrics.tsv`, `gene_calling_discovery_flags.tsv`, optional `gene_calling_evidence.tsv`, and `logs/`.
