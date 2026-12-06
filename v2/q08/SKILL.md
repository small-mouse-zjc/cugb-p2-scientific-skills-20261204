---
name: source-grounded-research-talk
description: Organize supplied research into an editable presentation for a specified audience, page count and speaking time, with evidence, transitions and Q&A linked to slides.
---

Read `/input/task.md`, `/input/case.json`, the full supplied research material and any template or starting deck. Treat the specified audience, goal, page count and speaking time as design constraints. Work under `/app/work`; final PPTX, plan, rendered PDF/PNG and case-specific `result.json` belong under `/app/output`.

Make a source ledger of the research question, design, decisive results, alternative explanations and limits. For each planned slide, choose one claim or question, a precise source locator, the visual that actually supports it, a narrative role, allotted seconds, spoken explanation and a transition to the next slide. Keep comparisons, units and uncertainty faithful to the source. Give background only the space the audience needs; use results to answer the opening question; end with a conclusion no stronger than the evidence.

Write the JSON plan in `README.md`, including `audience`, `goal`, `duration_seconds`, `required_slides`, page-level `seconds`, `notes`, `transition`, `evidence` and `qa`. Run `python /skills/weekly-skill/slides.py validate /app/work/plan.json /app/work/plan-check.json`; correct any missing source, invalid Q&A reference or time mismatch before building. Build with `slides.py build PLAN OUT --template TEMPLATE` when a real template is supplied. If a starting deck must be retained, adapt it in a native editor while keeping its master and required slides. Never reconstruct numeric charts from appearance alone.

Render the PPTX with `slides.py render`, inspect every page and revise crowded pages or timing before delivery. Check that Q&A answers cite their slide and source; where the paper cannot answer, explicitly say what is unknown. Return the actual files, source map, constraints check, status and uncertainty in `result.json` with the original case fields and `case_id`. A failed render or unsupported claim is a partial deliverable, not a completed one. The example is synthetic.


## Structural self-check (required before publishing)

Run the deck audit on the built file and do not report completion while it fails:

```
python /skills/weekly-skill/deckcheck.py /app/output/<deck>.pptx /app/output
```

It reads the real PPTX rather than the preview and reports what a preview hides: shapes running outside the canvas, type below 8 pt, pictures stretched away from their native aspect ratio, missing title slots and missing page numbers, together with master and layout counts. It writes `deck-audit.json` and exits non-zero on a hard defect — fix the deck and rerun instead of shipping a deck that fails it. A pass proves structure and provenance only; the numbers, captions and claims still need a read against the source paper.
