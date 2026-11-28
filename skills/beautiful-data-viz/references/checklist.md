# Beautiful Data Viz Checklist

Run this pass before calling a chart, figure, or dashboard view done.

## 1) Integrity (never tell a lie)

- Chart choice matches the data structure; a sentence or table is used when it communicates better than a plot.
- Encodings match semantics (ordered data -> ordered axis; categories -> discrete encodings).
- Axes scales are appropriate (avoid deceptive truncation unless explicitly justified and clearly labeled).
- Uncertainty is represented when it matters (CI bands, error bars, quantiles).
- Aggregations are explicit (mean vs median; rolling window; binning).
- Comparison context is present when the claim depends on it (baseline, target, prior period, cohort, reference line, or companion series).

## 2) Typography and readability (works at the size it will be seen)

- Uses **IBM Plex Sans** (with clean sans-serif fallback if uninstalled on the host), never default matplotlib DejaVu Sans or stock look.
- **No small or micro text:** axis labels, ticks, direct labels, and legends are comfortably readable at the final embed/print width (>= 9 pt in print/paper, >= 11 pt in notebooks, >= 13 pt on slides). Never shrink text to fit crowded boxes—expand the panel or simplify labels instead.
- Labels include **units** and consistent numeric formatting (%, thousands separators).
- Long category names are wrapped, abbreviated, or switched to a horizontal layout (`barh` / dot plot).

## 3) Visual hierarchy and no in-figure titles

- **No plot titles, suptitles, or subplot titles inside the figure.** Titles and captions belong in the figure legend below the figure. Use only concise bold panel letters (`A`, `B`, `C`) for multi-panel layouts.
- One primary element (data marks) gets the highest contrast; secondary elements (spines, subtle guides, annotations) stay quieter.
- Prefer direct labels over legends; keep a legend only when direct labels would collide.

## 4) Data-ink and chart form

- Remove top and right spines, chart borders, shadows, gradient fills, and non-data decoration.
- Gridlines are absent by default; if precision reading matters, use faint horizontal gridlines only.
- Avoid pie charts, 3D effects, decorative gauges, and dual y-axes. Use horizontal bars, flat 2D marks, text plus sparklines, or small multiples.
- Replace overloaded multi-series plots with small multiples sharing scales across panels.
- Use slopegraphs for before/after comparisons and sparklines for compact trend context.

## 5) Layout and minimal whitespace (tight, never bloated)

- Eliminate wasted whitespace: tight data margins (`margins(x=0.02, y=0.04)`), compact `constrained_layout=True` padding (`w_pad`, `h_pad`, `wspace`, `hspace`), and tight figure aspect ratios.
- Legends never create a dead column or row of empty space; place compactly inside or directly along the edge without shrinking the plot area.
- Export with `bbox_inches="tight"` and `pad_inches=0.02`.

## 6) Color and anti-stock aesthetics

- **Zero default library or stock LLM palettes** (`tab10`, seaborn default, ggplot2 hue/rainbow, Plotly default, generic blue-purple gradients).
- Marks stay neutral grey by default; every color present encodes a category, the one highlighted finding, or an ordered/signed quantity using a curated palette from [palettes.md](palettes.md).
- Past three or four categorical colors, group the rest as grey "Other", facet, or use a table.
- Color is never the only encoding: pair with position, shape, line style, or direct label, and confirm every distinction survives a greyscale copy (`Image.open(path).convert("L")`).
- Keep light sand/parchment/stone tones (`#E7D8C3`, `#F5EBDD`, `#DEDED2`) for fills/bands, never thin lines or text on white; keep bright yellow (`#FFD700`) for dark backgrounds.
- Static exports include alt text in the surrounding document; interactive charts never hide essential values behind hover-only behavior.

## 7) Responsive and interactive use

- At narrow widths, reduce tick density, abbreviate labels, or switch vertical bars to horizontal bars.
- Animation explains state change only; respect reduced-motion settings on the web.
- Dark-mode figures use an intentional palette (for example `vivid_dark` or `#FFAF00` accent on `#151515`); never blindly invert light-mode colors.
- Figures in one paper, deck, or dashboard share palette, typography, and line widths.
