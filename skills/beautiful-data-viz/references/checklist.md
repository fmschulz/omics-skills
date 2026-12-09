# Beautiful Data Viz Checklist

Run this pass before calling a chart, figure, or dashboard view done.

## 1) Integrity (never tell a lie)

- Data are real and decoupled from code: plotted values, error bars, and intervals match the structured input file (CSV, TSV, or JSON); no invented points, silent smoothing, or screenshot tracing.
- Chart choice matches the data structure; a sentence or table is used when it communicates better than a plot.
- Encodings match semantics (ordered data -> ordered axis; categories -> discrete encodings).
- Axes scales are appropriate; linear value bars start at zero unless a truncated axis is explicitly justified and clearly labeled.
- Uncertainty is represented when it matters (CI bands, error bars, quantiles), and shaded bands state what they represent (95% CI, ±1 SD, ±1 SE, IQR) in the legend or caption.
- Aggregations are explicit (mean vs median; rolling window; binning).
- Comparison context is present when the claim depends on it (baseline, target, prior period, cohort, reference line, or companion series).

## 2) Typography and readability (works at the size it will be seen)

- Uses **IBM Plex Sans** (with clean sans-serif fallback if uninstalled on the host), never default matplotlib DejaVu Sans or stock look.
- **No small or micro text:** the figure is authored at its final print/embed width (or fonts are scaled proportionally for downscaling) so axis labels, ticks, direct labels, and legends stay readable (>= 9 pt in print/paper, >= 11 pt in notebooks, >= 13 pt on slides). Never shrink text to fit crowded boxes; expand the panel or simplify labels instead.
- Labels include **units** and consistent numeric formatting (%, thousands separators); log and `log2` axes use clean powers of 10 or explicit readable ticks without collisions.
- Long category names are wrapped, abbreviated, or switched to a horizontal layout (`barh` / dot plot).

## 3) Visual hierarchy and no in-figure titles

- **No plot titles, suptitles, or subplot titles inside the figure.** Titles and captions belong in the figure legend below the figure. Use only concise bold panel letters (`A`, `B`, `C`) for multi-panel layouts. If an in-figure title is explicitly requested (such as a standalone slide), keep it to one factual line with zero AI-style subtitles, kickers, or takeaway taglines.
- One primary element (data marks) gets the highest contrast; secondary elements (spines, subtle guides, annotations) stay quieter.
- Prefer direct labels over legends; keep a legend only when direct labels would collide, and confirm it covers zero data points, curves, bars, error bars, or CI bands (otherwise add y-axis headroom or place it compactly above the axes).

## 4) Data-ink and chart form

- Remove top and right spines, chart borders, shadows, gradient fills, and non-data decoration.
- Gridlines are absent by default; if precision reading matters, use faint horizontal gridlines only and keep them behind the data (`axes.axisbelow = True`).
- Sparse line series (`<= 15` points) pair line styles with distinct haloed markers; dense series (`> 15` points) omit markers.
- Confidence bands use translucent same-color fills (`alpha` 0.20 to 0.24, `linewidth=0`) drawn behind the central line; grouped bars pair fills with distinct hatches, crisp dark edges, and capped error bars.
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

## 8) Export and visual inspection

- Static figures save both editable vector output (`.svg` with `svg.fonttype = "none"` and/or `.pdf` with `pdf.fonttype = 42`) and a `300 dpi` `.png` preview, and regenerate cleanly from the separated data file and script.
- Open and visually inspect the rendered PNG at target size (plus a greyscale copy) before delivering; when delivering editable SVG, verify the rendered SVG in the target viewer or confirm IBM Plex Sans is installed there so font fallback does not clip or shift labels. Never treat uninspected plotting code as done.
