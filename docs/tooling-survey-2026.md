# Tooling

The default tool for each analysis step, with the version the skills' commands were last checked against (updated 2026-11-28). These versions are not install pins: at project setup, install the newest release, verify options (`--version`, `--help`), and lock it in `pixi.lock`. Check stage databases via `skills/omics-pipeline/scripts/check_databases.py` (`BIO_DB_ROOT` or `config/databases.toml`) and record versions, sources, dates, and checksums in `tasks/METHODS.md`.

| Step | Primary default (HPC and workstation) | Alternative / GPU or compute profile |
| --- | --- | --- |
| Read QC (short) | `fastp` v1.4.0; BBDuk via `bryce911/bbtools:40.05` (contaminants/host) | None |
| Read QC (long) | Dorado trimming at basecalling; FASTQ-only: `Porechop_ABI` 0.5.1 then `chopper` v0.15.0 | `Pychopper` (full-length cDNA); `Filtlong` v0.3.1 only when plasmid loss is acceptable |
| Read profiling | `sylph` v1.0.0 on GlobDB r232 `c1000` (workstation) or `c200` (HPC) | None |
| Read mapping (short) | `strobealign` v0.20.0 (`--aemb` for SemiBin2 `>=5` samples) | BBMap (`40.05`); `bwa-mem2` 2.3; NVIDIA Parabricks `fq2bam` |
| Read mapping (long) | `minimap2` v2.31 (`map-ont`, `map-hifi`, `map-pb`) | Parabricks `minimap2` |
| Assembly | `spades.py --isolate` v4.3.0; `metaspades.py` (HPC) or `MEGAHIT` v1.2.9 (fast/low-RAM); `nanoMDBG` (`metaMDBG` v1.4 `--in-ont`) / `metaMDBG` (HiFi) / `myloasm` v0.7.0; `Autocycler` v0.8.0 (bacterial isolate consensus) | `Flye` / `metaFlye` v2.9.6 fallback or comparator |
| Assembly QC | `QUAST` v5.3.0 / `MetaQUAST --max-ref-number 0` | None |
| Domain triage | **QuickClade** via `bryce911/bbtools:40.05` (`percontig`, offline RefSeq spectra, calibrated `>=3 kb` & `k3dif <= 0.055`) + **Tiara** v1.0.3 (eukaryotes) + **geNomad** v1.13.0 | **Whokaryote** / **DeepMicroClass** corroboration; **GTDB-Tk** 2.8.0 (HPC) vs QuickClade + marker trees (workstation) |
| Binning | **QuickBin** via `bryce911/bbtools:40.05` (primary internal binner); `CoverM` v0.8.0 | **SemiBin2** v2.6.0 (CUDA GPU / multi-sample) or **COMEBin** for higher recovery; `MetaBAT2` v2.18 legacy baseline |
| Bin QC | `CheckM2` v1.1.0 (`--lowmem` on laptops) + `GUNC` v1.1.1 (`progenomes_3`); `EukCC` v2.2.0 (`eukcc2_db_ver_1.2`) | `compleasm` v0.2.6 for single eukaryotic assemblies |
| Gene calling | `Pyrodigal` v3.7.1 (prokaryotes); `pyrodigal-gv` v0.3.2 (viruses); `BRAKER3` v3.0.8 (HPC with evidence) / `MetaEuk` (CPU/metagenomes) | `Tiberius` v2.0.9 (GPU *ab initio* for covered clades, preprint); standalone `prodigal-gv` 2.11.0 to match ViroSync; `BRAKER4` opt-in beta only |
| ncRNA | `tRNAscan-SE` v2.0.13 (domain flag), `Infernal` v1.1.5 (`cmsearch` with Rfam 15.1 and whole-assembly fixed `-Z`), `ARAGORN` (tmRNA) | None |
| Protein families | `MMseqs2` 18-8cc5c `easy-cluster` (`<genome>~<protein>` safe IDs) | `mmseqs easy-linclust` (very large sets); `Proteinortho` 6.3.7 (orthology) |
| Annotation | `pyhmmer` (Pfam 39.0, fixed `Z`), `eggNOG-mapper` v2.1.15 (eggNOG 5.0.2), `DIAMOND` v2.2.8 (clustered nr) + `TaxonKit` v0.20.0 (`lca -s ";"`) | `MMseqs2-GPU`; `Bakta` v6.0 (high-quality bacteria); `PGAP` (archaea/MAGs); `InterProScan 6` (`--no-matches-api`); optional `Phold` / `Baktfold` / `DeepKOALA` |
| Phylogenetics | `MAFFT` v7.526 or `FAMSA2` v2.5.2 (large sets); `ClipKIT` v2.14.0 (`trimAl` alternative); **`VeryFastTree` v4.0.5 FIRST**, then **`IQ-TREE 3` v3.1.4** (final trees; `--fast` for rapid ML screening); `ete4` v4.4.0 | `VeryFastTree` alone for `>2,000` taxa |
| Viromics | `geNomad` v1.13.0 (DB v1.9), `CheckV` v1.1.1 (DB v1.5); branch-scoped: **GVClass** v2.2.0 (giant viruses; sufficient without vConTACT3), **vConTACT3** 3.2.4 + **Phold** v1.3.0 (phages), **ViroSync** v1.3.1 (endogenized viruses / EVEs) | Playbook markers/trees (`other` branch) |
| Structure | `Foldseek` 10-941cd33 (CPU `--split-memory-limit` / `--sort-by-structure-bits 0`); `Phold` v1.3.0 (phage 3Di) & optional `Baktfold` v0.4.0 (bacterial 3Di, preprint) | `Boltz-2` v2.2.1 (GPU complexes/ligands); `ColabFold` v1.6.3; `ESMFold`; `Foldseek --gpu 1` (static GPU build); `TM-Vec` / `TM-Vec 2s` (GPU) |

When a skill changes a default tool or checked version, update this table in the same commit; `python3 scripts/check_tool_versions.py` reports guides behind the newest GitHub release.
