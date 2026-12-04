# Tabular chart example

This synthetic example illustrates the interface. Save as `measurements.csv` and `spec.json` in the same directory.

```csv
Minutes,Signal,StandardError,Group
0,10,1.1,A
2,14,1.0,A
0,9,0.6,B
2,12,0.8,B
```

```json
{
  "case_id": "synthetic-chart-demo",
  "size_mm": [130, 80],
  "dpi": 300,
  "panels": [
    {
      "source": "measurements.csv",
      "kind": "line",
      "x": "Minutes",
      "y": "Signal",
      "series": "Group",
      "error": "StandardError",
      "error_label": "Mean ± SE",
      "xlabel": "Time (min)",
      "ylabel": "Signal (a.u.)"
    }
  ]
}
```

Run `python chart.py spec.json exports`. Expected files are the SVG with live text and four identifiable point marks, PDF and PNG previews, the editable specification and a JSON audit with source hashes and row/column references. Review the YAML frontmatter and the task-specific result contract separately.

If an article provides an inequality, place the threshold in the y column and put the source comparison operator in a separate column. Set `qualifier` to that column's name and enter `=` for any exact rows. Bar and scatter panels show inequalities as a marker at the reported boundary and an arrow into the allowed range. A strict bound uses an open marker. Keep the original quotation and transformation in the source map. The helper reports a bound as a bound and rejects uncertainty lengths attached to it.

Supported `kind` values are line, scatter, bar, heatmap and box. Line and scatter support categorical x with `x_mode: "category"`. Use `series_order`, `x_order` or `y_order` only when a meaningful order is supplied. `where` filters exact cell strings with a scalar or a list of allowed values per column. A heatmap requires `z` and `zlabel`. A boxplot reads already-published limits via `quantiles` with keys `low`, `q1`, `median`, `q3`, and `high`. Add `n` as a source column for the audit and annotate sample counts according to the work order. Enter asymmetric error bars as source magnitudes using `error_low` and `error_high`. Absolute error endpoints must first be explicitly converted from documented fields. Use `missing: "report-and-skip"` only if omission is permissible. Numeric text must use a decimal point. Choose an installed font for the text script with `font` where needed. Use `formats` for PDF/PNG/TIFF/EPS in addition to SVG. RGB output is recorded. Complete additional journal-specific conversions only where verifiable.

For an SVG edit, first inspect IDs with an SVG editor or XML reader. Given an editable SVG containing a text node with ID `x-title`, save this example patch as `edit.json`.

```json
[
  {"id": "x-title", "text": "Time (min)", "expect": "Time", "source": "Task note 2"}
]
```

Run `python svg_edit.py starting.svg edit.json revised.svg`. An attribute-only change supplies `attribute`, `value`, and `expect` instead. Reopen revised.svg and export it with the SVG program available in the runtime. The edit program records the starting and revised file hashes and changes in `revised.edit.json`.
