# Source table chart interface

Use `python chart.py spec.json output-dir` with Python 3.10+, Matplotlib 3.8+, and openpyxl 3.1+ for Excel. A UTF-8 `spec.json` needs `source` (relative CSV/TSV/XLSX), `kind` (`scatter`, `line` or `bar`), `x`, `y`, `x_label`, `y_label`, and `source_locator`. Optional fields: `sheet`, `group`, `error`, `error_meaning`, `title`, `where`. Error values are nonnegative magnitudes, never unexplained endpoints. `where` matches exact source cell strings.

The command writes `chart.svg` (editable vector text), `chart.pdf`, `chart.png`, `chart-spec.json`, and `chart-audit.json` (source hash, columns and all used rows). Reopen each export and compare marks with source rows. Transformations or hand-transcribed values need a separate source map and explanation. The script intentionally rejects unsupported chart types; use a suitable scientific plotting program for a task requiring heatmaps, box plots or other formats.

The supplied work order controls output names and `result.json` fields. `example.json` and `example.csv` are synthetic examples only. Run `python chart.py example.json demo` to check the local installation.
