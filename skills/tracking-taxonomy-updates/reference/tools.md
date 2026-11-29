# Tool cheat sheets (QuickClade 40.05, Tiara, GTDB-Tk, EukCC, vConTACT3, GVClass, TaxonKit)

**Last verified:** 2026-11-28
**Tool version/release checked:** QuickClade / BBTools `40.05` (`bryce911/bbtools:40.05`, digest `sha256:b39c1c2a9bbbafefc1662d20607eece9ed4d4db72506760735062df3cd23f6ec`); Tiara v1.0.3 (paper/CLI checked); Whokaryote / DeepMicroClass (literature checked); GTDB-Tk 2.8.0 / GTDB Release 232; EukCC v2.2.0 (`eukcc2_db_ver_1.2`); vConTACT3 3.2.4 (bioconda 3.1.6); GVClass v2.2.0 / resources v2.1.0; TaxonKit v0.20.0
**Official docs/manual:** https://bbmap.org/tools/quickclade ; https://github.com/ibe-uw/tiara ; https://ecogenomics.github.io/GTDBTk/ ; https://eukcc.readthedocs.io/ ; https://vcontact3.readthedocs.io/ ; https://github.com/NeLLi-team/gvclass ; https://bioinf.shenwei.me/taxonkit/usage/
**Release/source:** https://hub.docker.com/r/bryce911/bbtools/tags ; https://github.com/ibe-uw/tiara/releases ; https://github.com/Ecogenomics/GTDBTk/releases/tag/2.8.0 ; https://github.com/EBI-Metagenomics/EukCC/tree/v.2.2.0 ; https://bitbucket.org/MAVERICLab/vcontact3 ; https://github.com/NeLLi-team/gvclass/releases/tag/v2.2.0 ; https://github.com/shenwei356/taxonkit/releases/tag/v0.20.0

Operational usage, caveats, and provenance capture for domain routing and taxonomy classifiers.

## First-pass routing contract

Run **QuickClade (`40.05`, `percontig`, offline `ref=`)** first as our primary internal triage tool, paired with **Tiara** for eukaryotic contig identification and **geNomad** for viral contigs on metagenomes.

| Evidence signal | Route | Downstream tool |
| --- | --- | --- |
| Bacteria / Archaea (calibrated QuickClade) | `prokaryote` | **GTDB-Tk** (HPC) or QuickClade + marker trees (workstation) |
| Eukaryota (QuickClade + **Tiara**, or Tiara rescue) | `eukaryote` | **EukCC** (bins), **compleasm** (assemblies), eukaryote gene calling; **ViroSync** for EVEs |
| Giant virus (`Nucleocytoviricota`, `Mirusviricota`, `Preplasmiviricota`) | `giant_virus` | `bio-viromics` -> **GVClass** + marker-gene phylogeny (`vConTACT3` not required) |
| Phage / prokaryotic virus | `prokaryotic_virus` | `bio-viromics` -> **vConTACT3** (+ optional **Phold**) |
| Short/distant (`<3 kb` or `k3dif > 0.055`), mixed, or conflicting | `manual_review` | Inspect or split before domain-specific tools |

---

## QuickClade (BBTools 40.05) — primary internal k-mer screen

- **Container:** `bryce911/bbtools:40.05` (digest `sha256:b39c1c2a9bbbafefc1662d20607eece9ed4d4db72506760735062df3cd23f6ec`).
- **Offline spectra requirement:** BBTools `40.05` omits the bundled `refseqA48_with_ribo.spectra.gz` (245 MB) and will send k-mer spectra to a remote server unless you pass an explicit local `ref=`. Extract `/bbmap/resources/refseqA48_with_ribo.spectra.gz` once from `bryce911/bbtools:39.85` into `$BIO_DB_ROOT/quickclade/` (or build a custom spectra file with `cladeloader.sh`) and always pass `ref=`.
- **Format & calibration (critical):**
  - `40.05` writes 21 columns in `format=machine` (dropping `ANI`, `WKID`, `KID`, `Completeness`, `KmerMatches` from 39.85) and uses `d__` prefixes on custom spectra (`sk__` on bundled RefSeq spectra). `quickclade_to_routing.py` reads by column header and supports both.
  - **Do not filter on `Confidence`:** empirical checks showed `Confidence` prints `d:98.5-100` even on random, shuffled, and 2 kb sequences. Filter per-contig claims by **`Q_Bases >= 3000`** and **`k3dif <= 0.055`** instead (defaults in `quickclade_to_routing.py`).

```bash
QUICKCLADE_REF="${QUICKCLADE_REF:-$BIO_DB_ROOT/quickclade/refseqA48_with_ribo.spectra.gz}"
test -s "$QUICKCLADE_REF"
mkdir -p "$RUN_DIR/taxonomy"
docker run --rm --network none -u "$(id -u):$(id -g)" \
  -v "$PWD":/work -v "$(dirname "$QUICKCLADE_REF")":/ref:ro -w /work \
  bryce911/bbtools:40.05 \
  quickclade.sh -Xmx8g contigs.fa percontig \
    ref="/ref/$(basename "$QUICKCLADE_REF")" \
    out="$RUN_DIR/taxonomy/quickclade_percontig.tsv" format=machine usetree threads="$THREADS"
```

For Apptainer/Singularity on HPC, replace `docker run` with `apptainer exec --bind "$PWD":/work --bind "$(dirname "$QUICKCLADE_REF")":/ref:ro --pwd /work docker://bryce911/bbtools:40.05`.

---

## Tiara — deep-learning eukaryotic & organellar contig classifier

- **Citation:** Karlicki et al. (2022) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btab672
- **Role:** Primary eukaryotic contig screen paired with QuickClade (`--tiara` in `quickclade_to_routing.py`). Classifies contigs into `bacteria`, `archaea`, `eukarya`, `organelle` (`mitochondrion`, `plastid`), and `unknown`.
- **Installation:** Install in a dedicated pixi feature/environment (PyTorch dependency) or use its biocontainer (`quay.io/biocontainers/tiara:*`) if its dependencies conflict with other tools.
- **Complementary checks:** **Whokaryote** (gene-structure classifier for `>=5 kb` contigs; Pronk and Medema (2022) *Microbial Genomics* https://doi.org/10.1099/mgen.0.000823) or **DeepMicroClass** (prokaryote/eukaryote/virus neural classifier; Hou et al. (2024) *NAR Genomics and Bioinformatics* https://doi.org/10.1093/nargab/lqae044) can corroborate ambiguous eukaryotic contigs. At the bin level, low prokaryotic coding density (`<0.85` from Pyrodigal or CheckM2 `Coding_Density`) is a fast orthogonal eukaryotic screen.

```bash
tiara -i contigs.fa -o "$RUN_DIR/taxonomy/tiara.tsv" -m 3000 -t "$THREADS" --probabilities
```

---

## GTDB-Tk — prokaryote genome taxonomy (Bacteria/Archaea)

- **Version checked:** GTDB-Tk 2.8.0 with GTDB Release 232 (`gtdbtk_r232_data.tar.gz`).
- **Compute footprint:** Needs ~100 GB disk and ~140 GB RAM for `bac120` (HPC default; on workstations/laptops use QuickClade + `skani` or marker trees instead).
- **2.8.0 behavior:** `classify` and `classify_wf` enforce one species ANI-radius rule (`--min_af`, default 0.5) and run the `skani` ANI screen by default (pass `--place_species` to still place ANI-matched species in `pplacer` trees).
- Verify before classifying: `test -d "$GTDBTK_DATA_PATH" && gtdbtk check_install`. Submit via `submit_taxonomy.sh gtdbtk bins "$RUN_DIR/taxonomy/gtdbtk"` (set `GTDBTK_EXTENSION=fna` if bins do not end in `.fa`).

---

## EukCC — eukaryotic MAG QC and lineage context

- **Version checked:** EukCC v2.2.0 with `eukcc2_db_ver_1.2` (`EUKCC2_DB`).
- **Traps:** `eukcc folder` skips files not ending in `--suffix` (default `.fa`), keeps the suffix in its `bin` column (strip before joining), and writes low-support bins to tab-separated `bad_quality.csv`.
- Submit via `submit_taxonomy.sh eukcc bins "$RUN_DIR/taxonomy/eukcc_bins"` (set `EUKCC_SUFFIX=.fna` if needed).

---

## GVClass (giant viruses) & vConTACT3 (phages)

- **GVClass v2.2.0** (resources v2.1.0, Zenodo `23381313`; container `oras://ghcr.io/nelli-team/gvclass:2.2.0`; Pitot et al. (2024) *npj Viruses* https://doi.org/10.1038/s44298-024-00069-7): **Sufficient on its own for giant-virus studies** (`Nucleocytoviricota`, `Mirusviricota`, `Preplasmiviricota`); do not require `vConTACT3`. Automatically runs contig contamination screening when the screen add-on is installed (`setup-db --with-screen`). See [../../bio-viromics/docs/gvclass-usage.md](../../bio-viromics/docs/gvclass-usage.md).
- **vConTACT3** (tag 3.2.4, bioconda 3.1.6; DB `v232`): Phage / prokaryotic-virus gene-sharing network taxonomy only. Always pass `--db-path "$VCONTACT3_DB"` and explicit `--threads`. See [../../bio-viromics/docs/vcontact3-usage.md](../../bio-viromics/docs/vcontact3-usage.md).

---

## TaxonKit — NCBI taxonomy toolkit

- **Version checked:** TaxonKit v0.20.0+ (required for the March 2025 NCBI rank update renaming `superkingdom` -> `domain` and adding `realm` for viruses; Shen and Ren (2021) *Journal of Genetics and Genomics* https://doi.org/10.1016/j.jgg.2021.03.006).
- **Multi-taxid trap:** DIAMOND `staxids` separates multiple taxids with `;` (`562;622`). Passing that directly to `taxonkit lineage` prints a warning and outputs a blank row while exiting 0. Always reduce multi-taxids first with `taxonkit lca -s ";"`!
- **Rank formatting:** Use `reformat2 -f "{domain|acellular root|superkingdom};{phylum};{class};{order};{family};{genus};{species}"`. Ensure `names.dmp`, `nodes.dmp`, `delnodes.dmp`, and `merged.dmp` are present in `~/.taxonkit` or `--data-dir` and count stderr warnings for missing taxids.

```bash
cut -f3 diamond_hits.tsv | taxonkit lca -s ";" -j "$THREADS" | cut -f2 \
  | taxonkit lineage -n -r -j "$THREADS" \
  | taxonkit reformat2 -j "$THREADS" \
    -f "{domain|acellular root|superkingdom};{phylum};{class};{order};{family};{genus};{species}" \
  | paste diamond_hits.tsv - > diamond_hits_with_taxonomy.tsv
```
