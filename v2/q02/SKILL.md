---
name: traceable-scientific-chart
description: Build or revise an editable publication chart from exact supplied table values, units, group definitions and uncertainty.
---

Read `/input/task.md`, `/input/case.json` and the actual data files before plotting. Work in `/app/work`, publish final files in `/app/output`, and keep the original output contract open while building.

For each requested plot, identify the authoritative table, columns, units, groups, comparison, uncertainty definition and required size. Use actual source rows; do not digitize a published image as exact numbers. If source values occur only in prose, transcribe them into a small CSV with an accompanying row-to-page map. Preserve sample size and comparison conditions. Do not calculate significance or uncertainty that the source does not provide.

For ordinary line, scatter or bar charts, create `spec.json` following `README.md` and run `python /skills/weekly-skill/chart.py /app/work/spec.json /app/output`. The script makes editable SVG text, PDF and PNG exports and an audit listing source rows and source hash. For bounds, heatmaps, box plots or other requested forms, use an appropriate scientific plotting tool with the same row-to-mark audit. Use a native chart editor when the case requires editability of an existing Office chart; preserve the original data and change only the requested content.

Open every export and compare at least one raw row from each series with its mark, then check axis units, legend, error meaning, labels, and clipping. For an edit, compare old and new values and record the source of the change. Return `/app/output/result.json` with the exact `case_id` and output keys, actual artifacts, evidence, changes, checks and any unresolved limitation.

`example.json` is synthetic. Requires Python 3.10+, Matplotlib 3.8+, and openpyxl for XLSX.
