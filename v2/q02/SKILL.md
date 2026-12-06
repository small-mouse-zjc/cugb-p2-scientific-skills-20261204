---
name: traceable-scientific-chart
description: Build or revise an editable publication chart from exact supplied table values, units, group definitions and uncertainty — bar, line, scatter, box, heatmap, band and multi-panel — with a row-level audit and a self-check gate.
---

Read `/input/task.md`, `/input/case.json` and the actual data files before plotting. Work in `/app/work`, publish final files in `/app/output`, and keep the original output contract open while building.

For each requested plot, identify the authoritative table, columns, units, groups, comparison, uncertainty definition and required size. Use actual source rows; do not digitize a published image as exact numbers. If source values occur only in prose, transcribe them into a small CSV with an accompanying row-to-page map. Preserve sample size and comparison conditions. Do not calculate significance or uncertainty that the source does not provide.

## Build the figure

Create `spec.json` (see `README.md`, copy `example.json`) and run:

```
python /skills/weekly-skill/chart.py /app/work/spec.json /app/output
```

`chart.py` writes `chart.svg` (text kept as real text), `chart.pdf`, `chart.png`, plus `chart-audit.json`, `chart-spec.json` and `chart-manifest.json`. It never invents values: every mark traces to a source row number recorded in the audit.

Supported `kind` values — use the one the case actually asks for instead of falling back to a generic plot:

| kind | Required fields | Use for |
|-|-|-|
| `bar` / `line` / `scatter` | `x`, `y`, optional `group`, `error` | comparisons, time series, correlation |
| `box` | `y`, optional `group` | replicate distributions, dispersion across conditions |
| `heatmap` | `x` (column), `y` (row), `value` | matrices, fold-change grids, correlation maps |
| `band` | `x`, `y`, `y_low`, `y_high` | confidence/envelope curves, range over time |
| `multi` | `panels: [...]`, optional `layout.cols` | figure with panels a/b/c in one file |

Optional `style` block: `figsize`, `dpi`, `font_size`, `title_size`, `palette`, `grid`, `spine`, `legend`. Change the container, not the data, when the target journal or template demands different proportions. `cmap`, `value_label` and `annotate` apply to heatmaps; `panel_label` labels a panel; `where` filters rows by exact column values before any row is plotted.

For an existing Office chart that must stay natively editable, edit the chart in place and preserve its data; do not replace it with a new picture.

## Self-check before publishing

Run the built-in gate and do not report success while it fails:

```
python /skills/weekly-skill/chart.py --check /app/output
```

It verifies every artifact hash against the manifest, that the SVG still contains real text nodes (labels not outlined), and that the audit records a non-zero number of plotted points. Then open the PNG/PDF yourself and check, one series at a time, that a mark matches its source row, and that axis units, legend, error-bar meaning, sample size, labels and clipping are correct. A hash match proves provenance, not scientific correctness — the visual check is still yours.

## Report

Return `/app/output/result.json` with the exact `case_id` and every `output_contract` field: artifact paths, source file and locator, column-to-mark mapping, row count plotted, export parameters, checks performed, and any unresolved limitation (for example an unsupported chart type that had to be edited natively). If a required value exists nowhere in the material, state that it is unavailable instead of substituting an estimate.

`example.json` and `example.csv` are synthetic. Requires Python 3.10+, Matplotlib 3.8+, and `openpyxl` for XLSX input.
