# Choosing colors when color is warranted

Read this only after the greyscale-first rule in [../SKILL.md](../SKILL.md) says a figure needs color. Default marks stay neutral grey. Color is warranted for three jobs:

| Job | Palette type | Example |
|-----|--------------|---------|
| A category the reader must tell apart | Qualitative (curated editorial palette) | Three treatment arms in one panel |
| The one highlighted finding | One accent on grey context | The single significant gene among many |
| An ordered or signed quantity | Sequential (lightness changes) or diverging (two hues around a neutral midpoint) | Abundance heatmap; log2 fold change |

**Never use default library or stock LLM palettes:** avoid matplotlib `tab10`, seaborn default, ggplot2 rainbow/default hue, Plotly default blue/red/green, and generic SaaS blue-purple gradients. In every case, pair color with a second encoding (position, shape, line style, or direct label) and check greyscale print legibility.

## 1) One accent

Most figures need only neutral greys plus one editorial accent for the finding:

- Light background: burnt rust `#D34B24` (or deep crimson `#A92717` / deep teal `#2F6F73`).
- Dark background: amber gold `#FFAF00` (or electric cyan `#00BFFF`).

`set_beautiful_style()` returns the matching value as `cfg.accent`. Pair the accent with a heavier line, larger marker, or direct label so the highlight survives greyscale print.

## 2) Curated editorial categorical palettes

Color at most three or four categories in one panel. Past that, show the rest in grey as "Other", facet into small multiples, or use a table. Keep one meaning per color across all figures in a paper or dashboard.

Pick one of the owner's curated palettes (all exported as `PALETTES` in [../assets/beautiful_style.py](../assets/beautiful_style.py)):

### A. Amber & Teal (`PALETTES["amber_teal"]`) — warm editorial
- `#D34B24` RGB `(211, 75, 36)` — burnt rust
- `#3C7F72` RGB `(60, 127, 114)` — deep teal
- `#FFAF00` RGB `(255, 175, 0)` — amber gold
- `#979202` RGB `(151, 146, 2)` — olive ochre
- `#CE7E00` RGB `(206, 126, 0)` — deep amber *(close in hue to `#FFAF00`; use the first four before adding this fifth color)*

### B. Berry & Slate (`PALETTES["berry_slate"]`) — muted journal editorial
- `#A54F6F` RGB `(165, 79, 111)` — dusty berry
- `#3D475F` RGB `(61, 71, 95)` — slate navy
- `#3C8D65` RGB `(60, 141, 101)` — sage green
- `#BCA24F` RGB `(188, 162, 79)` — muted ochre

### C. Teal, Terracotta & Sand (`PALETTES["teal_terracotta"]`) — earth tones + dark anchor
- `#2F6F73` — deep teal
- `#C46B3E` — terracotta
- `#D4A437` — ochre gold
- `#3B2F2A` — espresso ink (anchor/primary dark)
- `#E7D8C3` — warm sand *(use for subtle fills, shaded bands, or diagram containers—not thin lines or text on white)*

### D. Slate, Clay & Sage (`PALETTES["slate_sage"]`) — botanical muted
- `#2F4F4F` — dark slate
- `#C96B45` — warm clay
- `#D8B24A` — mustard gold
- `#7F8B7A` — muted sage
- `#F5EBDD` — warm parchment *(use for subtle fills, shaded bands, or containers—not thin lines or text on white)*

### E. Crimson, Navy & Brass (`PALETTES["crimson_navy"]`) — classic publication editorial
- `#A92717` RGB `(169, 39, 23)` — deep crimson
- `#2C395C` RGB `(44, 57, 92)` — deep navy
- `#B9A727` RGB `(185, 167, 39)` — antique brass
- `#A2A0B3` RGB `(162, 160, 179)` — cool lavender-grey
- `#DEDED2` RGB `(222, 222, 210)` — warm stone *(use for subtle fills/background context—not thin lines on white)*

### F. Vivid Accent (`PALETTES["vivid_dark"]`) — dark mode / slides / high-contrast highlight
- `#FF77FF` — vivid pink (73% lightness)
- `#00BFFF` — electric blue (50% lightness)
- `#FF6F00` — vivid orange (50% lightness)
- `#FFD700` — gold (50% lightness; *best on dark backgrounds—avoid thin yellow lines or text on white*)

### Colorblind fallback (`PALETTES["okabe_ito"]`)
Use Okabe-Ito when a venue requires it or when a chosen palette fails a color-vision check ([Color Universal Design](https://jfly.uni-koeln.de/color/)). Repeat the [proof checks](checklist.md#8-export-and-visual-inspection) after a change.
`["#E69F00", "#56B4E9", "#009E73", "#0072B2", "#D55E00", "#CC79A7", "#F0E442", "#000000"]`.

Hue alone separates categories poorly in greyscale; always combine curated colors with distinct marker shapes, line styles, or direct labels.

## 3) Sequential scales

For magnitude, use a perceptually uniform map whose lightness rises monotonically so it reads in greyscale: `cividis`, `mako`, `rocket`, `viridis`, seaborn `crest`, or a single-hue grey ramp (`Greys`). Avoid the end of a map that fades into the background for thin lines or points.

## 4) Diverging scales

For data around a meaningful midpoint (0, baseline, target), use two hues with a neutral center anchored on the midpoint (`TwoSlopeNorm` in matplotlib, `zmid` in Plotly, `midpoint` in `scale_fill_gradient2`). Prefer `RdBu`, `PuOr`, or seaborn `vlag` (or a custom diverging ramp built between two curated editorial anchors such as `#2F6F73` <-> `#F5EBDD` <-> `#C46B3E` or `#2C395C` <-> `#DEDED2` <-> `#A92717`). Because diverging maps lose sign in greyscale, attach signed value labels, contours, shapes, or hatching when sign matters.

## References

- Okabe-Ito Color Universal Design: https://jfly.uni-koeln.de/color/
- Matplotlib colormap guidance: https://matplotlib.org/stable/users/explain/colors/colormaps.html
- Seaborn palette tutorial: https://seaborn.pydata.org/tutorial/color_palettes.html
