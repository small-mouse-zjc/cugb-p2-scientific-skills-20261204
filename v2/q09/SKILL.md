---
name: whole-deck-template-refit
description: Adapt an entire academic PowerPoint to a supplied template while preserving scientific content, editable objects and actual master/layout inheritance.
---

Read `/input/task.md`, `/input/case.json`, `environment/resources.yaml`, the actual template, any starting deck and the underlying paper. Use the case's exact slide count, audience, language, timing and output fields. Work in `/app/work`; save real deliverables early in `/app/output`.

1. Inspect the target with `python /skills/weekly-skill/slides.py inspect TEMPLATE.pptx /app/work/template.json`. It records all masters/layouts, placeholder geometry, theme fonts/colors and example slide objects. View representative template pages. Derive the whole style: cover/content/visual/closing layouts, typography, colors, usable area, footers and page numbering. If required artwork exists only on an example slide, clone and edit that native slide with a suitable editor; layout inheritance alone will not reproduce it.
2. When a starting deck is supplied, run `slides.py extract START.pptx /app/work/plan.json` and inspect its original pages. This inventories text, notes, pictures, tables and common charts. Review every uncertainty: groups, unsupported charts, equations, animations, cropped panels and connectors may need native editing. Preserve their scientific meaning and editability. Retain a source-page to destination-page map; never silently drop unsupported content. Check claims, numeric values, units, figure captions and limitations against the actual paper. A source slide locator is not a substitute for a paper locator.
3. Prepare the short JSON plan in `README.md`. Each page has its purpose, supported title, concise body, actual visuals, notes and paper evidence. Use inspected `layout_index` values when the role needs a specific layout; the helper can select ordinary layouts by placeholder structure. Use `visuals` for multiple objects. Keep source comparisons, uncertainty and figure labels intact. For a new deck, organize question → design → evidence → limits → takeaway within the requested count. For adaptation, preserve the starting story unless changes are requested.
4. Build with `python /skills/weekly-skill/slides.py build /app/work/plan.json /app/output/refitted.pptx --template TEMPLATE.pptx`. The tool retains the template's real masters, layouts and theme, uses its containers and inherited text styles, and fits images without stretching. Read the `.report.json`. Resolve overflow and unsupported-object warnings through shorter wording, a better layout or native editing. Do not force dense content into unreadable small type. Preserve supplied chart uncertainty/error bars through a capable native editor when the helper does not support them.
5. Render once with `slides.py render /app/output/refitted.pptx /app/output/previews`; inspect every page. Check template style, full-deck consistency, reading order, legibility, figure integrity, citations, notes, footer and numbering. Check the PDF page count and editable objects against the starting file. Correct a demonstrated issue, then rerender. Renderer failure leaves the editable deck intact; report a partial result with its actual error instead of claiming a preview exists.

Write `/app/output/result.json` with the exact `case_id` and every original `output_contract` field: actual PPTX/PDF/PNG paths, source/page and style mapping, hashes, change record, verified checks, status and unresolved issues. Code checks establish file structure and provenance, not scientific correctness or visual quality. Use the available runtime tools instead of installing large software during a timed case. The bundled example is synthetic; no prepared formal answers are included.


## Structural self-check (required before publishing)

Run the deck audit on the built file and do not report completion while it fails:

```
python /skills/weekly-skill/deckcheck.py /app/output/<deck>.pptx /app/output
```

It reads the real PPTX rather than the preview and reports what a preview hides: shapes running outside the canvas, type below 8 pt, pictures stretched away from their native aspect ratio, missing title slots and missing page numbers, together with master and layout counts. It writes `deck-audit.json` and exits non-zero on a hard defect — fix the deck and rerun instead of shipping a deck that fails it. A pass proves structure and provenance only; the numbers, captions and claims still need a read against the source paper.
