# Boltz-2

Biomolecular structure and interaction prediction model (proteins, DNA, RNA, ligands, complexes, and binding affinity; MIT license).

**Last verified:** 2026-11-28
**Tool version/release checked:** Boltz v2.2.1 (CLI options, YAML schema, and affinity fields checked against source; not smoke-tested locally)
**Official docs/manual:** https://github.com/jwohlwend/boltz
**Release/source:** https://github.com/jwohlwend/boltz/releases/tag/v2.2.1

- **Citation:** Passaro et al. (2025) *bioRxiv* https://doi.org/10.1101/2025.06.14.659707 (preprint)

## Installation

Keep Boltz in its own Pixi environment/feature to avoid CUDA/PyTorch conflicts:

```bash
pixi add --pypi "boltz[cuda]"   # CUDA GPU (adds cuEquivariance kernels)
pixi add --pypi boltz           # CPU or non-CUDA fallback
```

## Input YAML Schema

Every input YAML sets `version: 1` and a non-empty `sequences` list (`protein`, `dna`, `rna`, or `ligand` with `smiles` or `ccd`). Without `--use_msa_server`, every protein must set `msa:` to a local `.a3m` path (or `empty` for single-sequence mode, lower accuracy).

```yaml
version: 1
sequences:
  - protein:
      id: A
      sequence: MKTAYIAKQRQISFVKSHFSRQ
      msa: ./A.a3m   # precomputed local MSA (or omit only with approved --use_msa_server)
  - protein:
      id: B
      sequence: GSLVPRGSHM
      msa: ./B.a3m
```

Add an optional `ligand` entry plus `properties: [{affinity: {binder: C}}]` when predicting small-molecule binding (`affinity_probability_binary` in `[0, 1]` and `affinity_pred_value` as `log10(IC50 uM)`).

## Key Commands

```bash
# Local precomputed MSAs (no external upload)
boltz predict input.yaml --out_dir $OUT/boltz

# Directory of YAML files with public MSA server (REQUIRES recorded user approval first!)
boltz predict input_configs/ --out_dir $OUT/boltz --use_msa_server
```

## Rules and Limitations

- **Privacy / approval gate:** `--use_msa_server` uploads query sequences to a public server. Obtain and record explicit user approval before passing it.
- **Hardware:** Run on a CUDA GPU node; VRAM scales rapidly with total residue/token count.
- **Confidence reporting:** Always record structure confidence metrics (pLDDT / ipTM / pTM) alongside predicted coordinates; treat affinity estimates as hypotheses requiring validation.
