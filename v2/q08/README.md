# Editable slide interface

Use Python 3.10+, python-pptx 1.0+, Pillow, and LibreOffice (`soffice`) for headless PDF export. Windows PowerPoint export is also supported. PyMuPDF adds per-page PNGs.

`python slides.py validate plan.json check.json` checks audience, goal, page count, page times, sources and Q&A slide references. `python slides.py inspect template.pptx template.json` lists master count, layout names/indexes, placeholder boxes and existing slide objects. `python slides.py build plan.json output.pptx [--template template.pptx]` creates a native editable deck, removing template example slides while retaining its masters and layouts. `python slides.py render output.pptx preview-dir` exports a real PDF and optional PNGs. `python slides.py revise start.pptx edits.json output.pptx` applies guarded edits to existing slides.

The UTF-8 talk plan requires `audience`, `goal`, `duration_seconds` and `slides`, plus `required_slides` when specified. Each slide needs `title`, and may have `role`, `body` (short strings), `notes`, `transition`, `seconds`, `evidence` (paper locators), `layout_index`, and one `visual`. Visuals accept `type: image` plus `path`, `type: table` plus `rows`, or `type: bar`/`line` plus `categories` and `series`. A visual may include `caption` and `box` in inches `[left, top, width, height]`. The optional `evidence_map`, `audience`, `duration_seconds` and `qa` fields stay in the editable plan. Validate the total time and Q&A against the task. The build report records page layouts and hashes; it does not claim scientific correctness.

For revision, `edits.json` is an array of `{page, type, ...}`. `replace_text` uses `before`, `after`; `table_cell` adds zero-based `row`, `column`; `notes` sets `after` and optional `before`; `add_table` uses `rows`; `add_bar` uses `categories`, `series`. Added visuals may provide `box` in inches. Every edit should include `evidence`. The script refuses ambiguous text matches.

Use original files as evidence, review actual exported pages, and populate the case-specific `result.json` independently. `example.json` is synthetic and only illustrates the interface.
