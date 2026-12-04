---
name: edit-academic-deck
description: Generate or revise editable academic PowerPoint slides with source-linked claims and target-local edits to a starting deck. Use for slide updates, data or figure corrections, audience edits, source-bound version diffs, and preview rendering.
---

# Edit and version academic slides

1. Read `/input/task.md`, `/input/case.json` and the actual source material. Identify the starting file, exact requested pages/objects and scope of permitted changes before opening the deck. Preserve a read-only original. Use `/app/work` for intermediate files and `/app/output` for the requested output. Keep the exact page count unless instructed otherwise.
2. Run `deck.py inspect` on the starting file and template. Preview the starting deck. Map requested edits to both the specific original object and a source locator. Record terms, values, units, figure numbers, targets and notes that have to change together. Keep chart data corrections grounded in supplied data.
3. For exact text or existing-note edits run `deck.py patch` with uniquely matching selectors and an explicit before/after value. It verifies other archive parts byte for byte and reports precise edits. Preserve mixed scientific styles and formatting by choosing the smallest exact text span. Inspect starting and revised renders at the same scale.
4. For several changes to editable text, notes, or new native visuals on a starting deck, use `revise.py START.pptx EDITS.json OUTPUT.pptx --preview-dir PREVIEWS`. Read [REVISION.md](REVISION.md) for target selectors and placement. For replacement of an existing picture, table, or chart, use native objects and preserve their original geometry and related edits when possible. For a supplied target template explicitly requiring full migration, inspect actual styles, extract existing source content, then build into the target layouts.
5. Write an initial task-specific `result.json` as soon as the revised PPTX and edit ledger exist. Include the exact `case_id`, original fields, input-source evidence, actual artifacts and remaining checks. Render a new PDF and PNG previews. Build a full reflow and render in one command with `deck.py build PLAN OUTPUT.pptx --template TARGET --preview-dir PREVIEWS` when the request calls for migration.
6. Compare the original and revised pages. Record requested changes and reasons, evidence locators, original and revised hashes, checked untouched areas, visual defects, and any unresolved objects. Update the result with marked partials where required.

Read `METHOD.md` for dependencies, plan, exact patch and preview commands. Use `example.json` only as an interface example.
