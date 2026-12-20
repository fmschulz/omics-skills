# Beautiful Data Viz Checklist

Run this pass before calling a chart, figure, or dashboard view done.

## 1) Integrity (never tell a lie)

- Data are real and decoupled from code: plotted values, error bars, and intervals match the structured input file (CSV, TSV, or JSON); no invented points, silent smoothing, or screenshot tracing.
- Chart choice matches the data structure; a sentence or table is used when it communicates better than a plot.
- Encodings match semantics (ordered data -> ordered axis; categories -> discrete encodings).
- Axes scales are appropriate; linear value bars start at zero unless a truncated axis is explicitly justified and clearly labeled.
- Uncertainty is represented when it matters (CI bands, error bars, quantiles), and shaded bands state what they represent (95% CI, ±1 SD, ±1 SE, IQR) in the legend or caption.
- State the summary, weighting, binning and unit of replication. Count distinct units, technical measurements and complete pairs separately. Check for duplicate keys before joining. Explain exclusions and censoring.
- Inspect ties at recorded precision and near-overlaps at print size. Offset points only across a categorical axis. For two measured coordinates, keep the center and add a count, split symbol or magnified detail. Separate mixed groups and match the visible counts to source IDs.
- Match repeated visits on the full key, such as site and specimen. Connect only consecutive observed visits. Show unmatched units, leave gaps for missed visits and report the denominator at each visit. Show within-unit summaries separately from technical repeats.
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
- Preserve the requested page size for print. Use a tight crop only on flexible canvases. Reflow panels or shorten labels if the layout is crowded. Keep data coordinates fixed when moving text.

## 6) Color and anti-stock aesthetics

- **Zero default library or stock LLM palettes** (`tab10`, seaborn default, ggplot2 hue/rainbow, Plotly default, generic blue-purple gradients).
- Marks stay neutral grey by default; every color present encodes a category, the one highlighted finding, or an ordered/signed quantity using a curated palette from [palettes.md](palettes.md).
- Past three or four categorical colors, group the rest as grey "Other", facet, or use a table.
- Pair color with position, shape, line style or a direct label. In greyscale and each color-vision simulation, follow each category through the key, crossings, overlapping bands and smallest marks against the actual background. Separate low contrast against the background from confusion between two groups.
- Keep light sand/parchment/stone tones (`#E7D8C3`, `#F5EBDD`, `#DEDED2`) for fills/bands, never thin lines or text on white; keep bright yellow (`#FFD700`) for dark backgrounds.
- Static exports include alt text in the surrounding document; interactive charts never hide essential values behind hover-only behavior.

## 7) Responsive and interactive use

- At narrow widths, reduce tick density, abbreviate labels, or switch vertical bars to horizontal bars.
- Animation explains state change only; respect reduced-motion settings on the web.
- Dark-mode figures use an intentional palette (for example `vivid_dark` or `#FFAF00` accent on `#151515`); never blindly invert light-mode colors.
- Figures in one paper, deck, or dashboard share palette, typography, and line widths.

## 8) Export and visual inspection

Save editable SVG with native text or PDF with embedded TrueType fonts and a 300 dpi PNG preview. Open the PNG at the intended size. Check the rendered SVG in its target viewer, including font substitution and line breaks. For a one-page figure PDF, run the [preflight script](../scripts/preflight.py) from the skill directory. Substitute the actual width.

```bash
uv run --script scripts/preflight.py build/fixture.pdf --width-mm 89 --out build/proof
```

Read `report.json` and inspect `original.png`, `grayscale.png`, `protan.png`, `deutan.png` and `tritan.png`. Check text and strokes after scaling by placed width divided by PDF width. The house floors are 9 pt for print text and 0.25 pt for strokes. Check embedded fonts, labels outside the page, overlaps and the signs of tick labels. Exit 1 means a check failed. Exit 2 means the input or command needs attention. Review warnings even on exit 0. Simulations help locate vulnerable distinctions. A reader still needs to check them. For a raster figure, pass its PNG to the same command for a color review. A PNG has no font or stroke data. The report marks those checks as unavailable. Render transparent artwork on its intended background first. The proof tool composites any remaining transparency on white. Use a separate output directory for each source.

## 9) Independent evidence check

Read the figure with its caption hidden. Record the comparison, direction, denominator and strongest exception. Then check those readings against the source.

1. Recompute counts, estimates and interval endpoints from raw records without calling the plotting transformation. Check full precision against the correct reference, such as 0 for differences or 1 for ratios. If a mark appears to touch a threshold, label the value or enlarge the region.
2. Trace one ordinary unit, the exception and every conclusion-changing comparison into the saved artwork. Recover positions from two labeled ticks and verify a third. For log axes interpolate in log space. Allow for rounding and export resolution. Check the pixels for hidden points or clipped whiskers.
3. Compare the caption, alt text, panel letters, units, tooltips and downloads with that calculation. Record expected and observed values, tolerance and coverage. Identify any disagreement or missing source. The [paired example](../examples/recipes.md#paired-observations-and-alternative-layouts) includes a runnable check for its own SVG format.

## 10) Stress tests for reused plots

Use isolated test copies and state the expected result first. Keep original records untouched and regenerate the delivery from them.

| Change | What must hold |
| --- | --- |
| Shuffle rows | Keys, chronological order, counts and estimates stay fixed. |
| Duplicate a key or omit a visit | Reject ambiguous duplicates. Show a gap for the missing visit and update counts. |
| Tie two endpoints or add a close neighbor | Retain each identity and distinguish labels at placement. |
| Remove an entire condition | Show an explicit no-data state and omit undefined estimates. |
| Reverse a comparison or move a bound just across the null | Regenerate ranking, labels, caption and alt text or flag prose for review. |
| Use the longest taxon label and narrowest width | Check the saved page for collisions and clipping. Wrap, split or recompose if needed. |

The review procedure draws on [Iris](https://github.com/JLSteenwyk/iris), especially its [evidence checks](https://github.com/JLSteenwyk/iris/tree/main/skills/verify-evidence) and [stress tests](https://github.com/JLSteenwyk/iris/tree/main/skills/stress-test-figure).
