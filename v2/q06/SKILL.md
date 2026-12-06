---
name: paper-to-clear-academic-slides
description: Turn the full supplied paper into a source-backed editable academic PowerPoint with readable figures, notes and a rendered PDF.
---

Read `/input/task.md`, `/input/case.json`, the complete paper and any supplied template. Work in `/app/work`, deliver actual files in `/app/output`, and use the case's exact output contract and `case_id`.

Build the story from the paper's question, experimental comparison, one or two decisive results, limits and conclusion. For every slide, write one supported takeaway and its paper page, figure or table locator. Check the original figure visually; crop it only after verifying that axes, all shown subpanels, units, legends and uncertainty indicators remain present. Use a native table or chart only when its numbers are directly supported. Put interpretation and transitions in speaker notes. Respect the requested slide count, language, audience and time.

Write a concise JSON slide plan using `README.md`. Run `python /skills/weekly-skill/slides.py build /app/work/plan.json /app/output/talk.pptx` with `--template /input/TEMPLATE.pptx` when the task supplies one. The result uses editable PowerPoint text, shapes, tables and charts; a source image is labelled as a source image. Run `python /skills/weekly-skill/slides.py render /app/output/talk.pptx /app/output/previews` to obtain an actual PDF and page previews. Inspect every page and correct cramped text or bad crops before marking complete.

Write `result.json` with real paths, page-to-source map, render check, changes and uncertainties. If the renderer or source is unavailable, report a partial result instead of claiming a preview exists. `example.json` is synthetic. Requires python-pptx, Pillow and an Office PDF renderer; PyMuPDF adds PNGs.
