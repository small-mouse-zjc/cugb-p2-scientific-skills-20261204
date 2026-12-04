---
name: edit-academic-deck
description: Generate or revise editable academic PowerPoint slides with source-linked claims and target-local edits to a starting deck. Use for slide updates, data or figure corrections, audience edits, source-bound version diffs, and preview rendering.
---

# Edit and version academic slides

1. Read `/input/task.md`, `/input/case.json` and the actual source material. Identify the starting file, exact requested pages/objects and scope of permitted changes before opening the deck. Preserve a read-only original. Use `/app/work` for intermediate files and `/app/output` for the requested output. Keep the exact page count unless instructed otherwise.
2. Run `deck.py inspect` on the starting file and template. Preview the starting deck. Map requested edits to both the specific original object and a source locator. Record terms, values, units, figure numbers, targets and notes that have to change together. Keep chart data corrections grounded in supplied data.
3. For exact text or existing-note edits run `deck.py patch` with uniquely matching selectors and an explicit before/after value. It verifies other archive parts byte for byte and reports precise edits. Preserve mixed scientific styles and formatting by choosing the smallest exact text span. Inspect starting and revised renders at the same scale.
4. For an existing picture, table, chart or a new shape on a target page, use editable `python-pptx` objects in the starting presentation and preserve the original slide relationship and geometry when possible. For a supplied new style template where the brief explicitly requires full migration, run `extract`, inspect actual styles, then `build`. For new pages with no target existing deck, build in the actual requested template. Do not recreate an entire starting deck to make a local change.
5. Render a new PDF and PNG previews. Make a page diff with requested changes and reasons, evidence locators, original and revised hashes, untouched checks, and any visual defects. For a new slice of deck, retain explicit page source mapping and speaker notes. Record any irregular original objects that prevented safe edits or changed unexpectedly.
6. Write the task-specific `result.json` with `case_id`, all original fields, actual artifacts, input-source evidence and residual issues. Do not count a successful format write as proof of scientific fidelity.

Read `METHOD.md` for dependencies, plan, exact patch and preview commands. Use `example.json` only as an interface example.
