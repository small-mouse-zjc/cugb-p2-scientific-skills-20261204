---
name: revise-editable-academic-slides
description: Revise a supplied PowerPoint in place by exact page and object, preserving other slides while updating source-backed text, tables, charts and notes.
---

Read `/input/task.md`, `/input/case.json`, the actual starting PPTX and paper. Keep the starting file untouched. Use `/app/work` for the edit plan and `/app/output` for the final deck and report.

Inspect the starting deck with `python /skills/weekly-skill/slides.py inspect START.pptx /app/work/starting.json`, then render its PDF. Locate the exact weak or incorrect objects and the supporting paper page, figure, table or data row. Write an edit list from `README.md` with page number, exact previous value, replacement and evidence. Use `replace_text`, `table_cell`, `notes`, `add_table` or `add_bar` where appropriate. Do not replace a numeric chart with decorative prose. If a replacement spans multiple rich-text runs or involves an unsupported object, edit that object with a native PowerPoint library or editor and document the change.

Run `python /skills/weekly-skill/slides.py revise START.pptx /app/work/edits.json /app/output/revised.pptx`. Preserve the required page count. Run `python /skills/weekly-skill/slides.py render /app/output/revised.pptx /app/output/previews`. Compare each changed page with its starting render, checking numbers, units, citations, notes, read order and untouched content. Write `result.json` with the exact case fields and `case_id`, the before/after record, source locators, actual files and remaining uncertainty.

The bundled example is synthetic. Requires python-pptx, Pillow and an Office PDF renderer; PyMuPDF adds PNGs.
