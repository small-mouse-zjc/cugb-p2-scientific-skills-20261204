---
name: research-schematic-from-evidence
description: Make or revise an editable scientific schematic whose entities and relations can be checked against the supplied paper or experiment record.
---

Read `/input/task.md`, `/input/case.json`, and the original files in `/input` before drawing. Use the exact requested output keys and filenames. Save all final files in `/app/output` and scratch files in `/app/work`.

Choose one bounded figure that answers the actual work order. Read the paper's relevant method, result, figure and caption; inspect the PDF page when spatial or graphical information matters. List every shown entity, group, arrow, numeric label, unit and legend item with its source page, panel, row or object. Keep observed relations distinct from an explanatory hypothesis. Do not fill gaps from background knowledge.

Choose the visual form that expresses the task: a topology for relations, a spatial schematic for geometry, or a source-linked panel for a supplied figure. For a relation topology, write `model.json` using `README.md` and run `python /skills/weekly-skill/figure.py /app/work/model.json /app/output`; it positions nodes from the supplied dependencies and exports editable SVG, PDF and PNG. For a spatial figure, use an appropriate native vector editor and preserve the evidence ledger. If the task asks to edit an existing editable figure, start from that source and preserve unrelated objects.

Inspect the PNG and the original source side by side. Confirm arrow direction, containment, measurements, legend and readable labels. Adjust the model and rerun if needed. Return `/app/output/result.json` with the exact `case_id` and all fields in the supplied `output_contract`, actual file paths, source locators, changes, checks and uncertainty. A missing source or failed preview is an explicit partial result.

See `README.md` and `example.json` for a synthetic example. Python 3.10+ and Matplotlib 3.8+ are required; use the provided scientific Python environment.
