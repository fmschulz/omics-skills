# Infernal `cmsearch` for rRNA and ncRNA detection

**Last verified:** 2026-11-28
**Tool version/release checked:** Infernal v1.1.5; Rfam 15.1
**Official docs/manual:** http://eddylab.org/infernal/Userguide.pdf ; http://eddylab.org/infernal/
**Release/source:** http://eddylab.org/infernal/ ; https://github.com/EddyRivasLab/infernal

Infernal applies covariance models (CMs) to search nucleotide sequences for RNA homologs. It replaces `barrnap` as the default rRNA caller because Rfam covariance models cover all three domains of life plus organellar variants.

- **Citation:** Nawrocki and Eddy (2013) *Bioinformatics* https://doi.org/10.1093/bioinformatics/btt509

## Installation and Rfam setup

```bash
pixi add infernal
# Check or fetch Rfam via $BIO_DB_ROOT/rfam/Rfam.cm (catalog entry: rfam)
curl -fL https://ftp.ebi.ac.uk/pub/databases/Rfam/15.1/Rfam.cm.gz | gzip -dc > "$BIO_DB_ROOT/rfam/Rfam.cm"
cmpress "$BIO_DB_ROOT/rfam/Rfam.cm"
```

## Rfam models for ribosomal RNA

| Domain | SSU rRNA | LSU rRNA | 5S | 5.8S |
| --- | --- | --- | --- | --- |
| Bacteria | RF00177 (16S) | RF02541 (23S) | RF00001 | — |
| Archaea | RF01959 (16S) | RF02540 (23S) | RF00001 | — |
| Eukaryotes | RF01960 (18S) | RF02543 (28S) | RF00001 | RF00002 |

## Default and relaxed search (with fixed `-Z`)

Compute `Z_MB` once from the **whole** assembly (twice the total nucleotides in megabases for both strands) and pass the same `-Z` to every chunk when splitting contigs; otherwise per-chunk E-values drift and relaxed runs keep inconsistent hits.

```bash
Z_MB=$(awk '!/^>/{n+=length($0)} END{printf "%.3f", 2*n/1e6}' assembly.fna)

# Default run: Rfam gathering thresholds + strict Rfam prefilters
cmsearch --rfam --cut_ga --nohmmonly --cpu $THREADS -Z $Z_MB \
  --tblout output.default.tbl Rfam.cm assembly.fna > output.default.cmsearch

# Relaxed run: drop BOTH --cut_ga and --rfam (--rfam applies strict 20 Gb filters that cost sensitivity)
cmsearch --nohmmonly --cpu $THREADS -Z $Z_MB \
  --tblout output.relaxed.tbl Rfam.cm assembly.fna > output.relaxed.cmsearch
```

In the relaxed run, count only hits marked `!` in the tblout `inc` column (`--incE`, default 0.01); ignore `?` hits. Record `-Z` and both default and relaxed counts in `ncRNA_census.tsv`.

## Quality gates

- Report counts per Rfam accession per assembly in `ncRNA_census.tsv`.
- A credible negative finding (default and relaxed both empty) is a required result.
- Chunked runs share one whole-assembly `-Z`.
