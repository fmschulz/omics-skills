# Viromics Tool Choice

**Last verified:** 2026-11-28
**Tool version/release checked:** geNomad v1.13.0 / DB v1.9; CheckV v1.1.1 / DB v1.5; GVClass v2.2.0 / resources v2.1.0; vConTACT3 3.2.4 (bioconda 3.1.6 / DB v232); ViroSync v1.3.1 / resources v1.3.0; Phold v1.3.0
**Official docs/manual:** https://portal.nersc.gov/genomad/ ; https://bitbucket.org/berkeleylab/checkv ; https://NeLLi-team.github.io/gvclass/ ; https://vcontact3.readthedocs.io/ ; https://nelli-team.github.io/virosync/ ; https://github.com/gbouras13/phold
**Release/source:** https://github.com/apcamargo/genomad/releases/tag/v1.13.0 ; https://pypi.org/project/checkv/ ; https://github.com/NeLLi-team/gvclass/releases/tag/v2.2.0 ; https://bitbucket.org/MAVERICLab/vcontact3/commits/tag/3.2.4 ; https://github.com/NeLLi-team/virosync ; https://github.com/gbouras13/phold/releases

Tool order, branch selection, database pairing, and caveats. Guides for specialized tools: [gvclass-usage.md](gvclass-usage.md), [vcontact3-usage.md](vcontact3-usage.md), [virosync-usage.md](virosync-usage.md).

## Workflow by study branch

1. **Domain triage** (`tracking-taxonomy-updates`: QuickClade `40.05` + Tiara + geNomad).
2. **Choose only the branch(es) your study needs** (check databases with `check_databases.py` using `--stage viromics-giant-virus`, `--stage viromics-phage`, `--stage viromics-endogenized`, or `--stage viromics-other`):
   - **`giant_virus`** (`Nucleocytoviricota`, `Mirusviricota`, `Preplasmiviricota`): **[GVClass](gvclass-usage.md) alone is sufficient** for taxonomy, completeness, and contamination, paired with core marker-gene phylogenies (`VeryFastTree` first, then `IQ-TREE 3`). **`vConTACT3` is NOT required.**
   - **`phage`** (bacteriophages / prokaryotic viruses): **geNomad** -> **CheckV** -> **[vConTACT3](vcontact3-usage.md)** for genus-to-order clustering and taxonomy, plus **Phold** (`phold run`, Bouras et al. (2026) *Nucleic Acids Research* https://doi.org/10.1093/nar/gkaf1448) for structure-informed annotation of hypothetical phage proteins.
   - **`endogenized`** (EVEs / GEVEs inside eukaryotic genomes): **[ViroSync](virosync-usage.md)** v1.3.1 directly on eukaryotic genome assemblies (with optional GVClass on excised giant-virus regions).
   - **`other`** (RNA viruses, ssDNA viruses, other eukaryotic viruses): **geNomad** + **CheckV** + group-specific marker HMMs, phylogenomics, and protein-family methods from the literature playbook. Never force phage-only clustering on non-phages.

| Tool | Branch / Role | Key output |
| --- | --- | --- |
| geNomad | Viral & plasmid detection (`phage`, `other`, triage) | `<prefix>_summary/<prefix>_virus.fna` |
| CheckV | Completeness, contamination & provirus trimming | `quality_summary.tsv` |
| **GVClass** | Giant-virus taxonomy & QC (`giant_virus`; sufficient on its own) | `gvclass_summary.tsv` |
| **vConTACT3** | Phage gene-sharing taxonomy (`phage` only) | `final_assignments.csv` |
| **ViroSync** | Endogenized viral element (EVE) detection in eukaryotes (`endogenized`) | `phase3_synthesis/virosync_predictions.tsv` |
| **Phold** | Phage hypothetical protein annotation via ProstT5 3Di + Foldseek (`phage`) | `phold_per_cds_predictions.tsv` |

## Versions, databases, and traps

- **geNomad v1.13.0 + DB v1.9:** `GENOMAD_DB` replaces the positional `DATABASE` argument when omitted. Always set `-t $THREADS` (defaults to every CPU). `<prefix>_virus.fna` (proviruses excised) feeds CheckV. Use `--splits 8` when RAM is tight. `--max-fdr` requires `--enable-score-calibration`.
- **CheckV v1.1.1 + DB v1.5:** Always set `-t $THREADS` and `-d "$BIO_DB_ROOT/checkv/checkv-db-v1.5"` (or `CHECKVDB`). PyPI installs need DIAMOND v2.2.0 (avoid v2.1.9) and HMMER v3.3.
- **GVClass v2.2.0 + resources v2.1.0:** Uses unified `gvclass` launcher (`oras://ghcr.io/nelli-team/gvclass:2.2.0`); automatically runs contig contamination screening when the screen add-on is installed (`setup-db --with-screen`; `--no-screen` disables); best on contigs/bins `>=30 kb` (`>=50 kb` preferred).
- **vConTACT3 (3.2.4 / bioconda 3.1.6, DB v232):** Needs Python 3.10-3.11, `--db-path "$VCONTACT3_DB"`, and explicit `--threads`. Add `--reduce-memory` on RAM-limited workstations.
- **ViroSync v1.3.1 + resources v1.3.0:** Runs on CPUs via Apptainer (`virosync_1.3.1.sif`) or Pixi; verify resources with `verify-resources` before batch runs.
- **Phold v1.3.0:** Runs on CPU (`phold run --cpu`) or NVIDIA GPU (`--foldseek_gpu`). Remember 3Di hits are not 3D structure alignments (report E-value/bitscore, not TM-score).

```bash
# Viral detection & QC
genomad end-to-end -t $THREADS --cleanup contigs.fna.gz $OUT/genomad "$BIO_DB_ROOT/genomad/genomad_db"
checkv end_to_end $OUT/genomad/contigs_summary/contigs_virus.fna $OUT/checkv \
  -d "$BIO_DB_ROOT/checkv/checkv-db-v1.5" -t $THREADS

# Phage structural annotation (optional)
phold run -i $PHAGE_GBK -o $OUT/phold -t $THREADS -d "$BIO_DB_ROOT/phold/phold_db" --cpu
```

## References

- geNomad: Camargo et al. (2023) *Nature Biotechnology* https://doi.org/10.1038/s41587-023-01953-y
- CheckV: Nayfach et al. (2020) *Nature Biotechnology* https://doi.org/10.1038/s41587-020-00774-7
- GVClass: Pitot et al. (2024) *npj Viruses* https://doi.org/10.1038/s44298-024-00069-7
- vConTACT3: Bolduc et al. (2025) *bioRxiv* https://doi.org/10.1101/2025.11.06.686974 (preprint)
- Phold: Bouras et al. (2026) *Nucleic Acids Research* https://doi.org/10.1093/nar/gkaf1448
