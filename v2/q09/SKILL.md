---
name: whole-deck-template-refit
description: Refit a full editable academic presentation to an actual supplied PowerPoint master, layouts, placeholders, typography and page geometry.
---

Read `/input/task.md`, `/input/case.json`, the target template, any starting deck and the underlying paper. Work in `/app/work`; deliver files in `/app/output` using the exact contract and `case_id`.

Inspect the real template with `python /skills/weekly-skill/slides.py inspect TEMPLATE.pptx /app/work/template.json`. Review its cover, content, visual and closing layouts, slide size, typography, colors, footers and usable bounds. Render template example pages if present. Map each source slide or paper claim to an appropriate destination role and layout index; preserve factual labels, numbers and image captions. For a starting deck, inspect and render it first, retain its page-to-page content mapping, and identify items that cannot be extracted safely.

Write a JSON plan with one supported claim per page, evidence, notes, visual and `layout_index` when needed. Build with `python /skills/weekly-skill/slides.py build /app/work/plan.json /app/output/refitted.pptx --template TEMPLATE.pptx`. This uses the target's real master and slide layouts and reflows all pages. Render the actual PDF/PNG with `slides.py render`. Check every page's master/layout, aspect ratio, typography, occupied bounds, image crop, footer and scientific content. Fix crowded pages by changing the chosen layout or shortening nonessential prose while keeping conditions intact.

Return a page-level style and source map plus `result.json` with actual paths, template hash, source hash, verified checks and unresolved objects. A background swap alone is incomplete. The example is synthetic. Requires python-pptx, Pillow and an Office PDF renderer.
