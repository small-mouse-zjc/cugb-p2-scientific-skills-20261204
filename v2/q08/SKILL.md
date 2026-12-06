---
name: evidence-led-talk-structure
description: Organize a research presentation for a specified audience and time, linking each slide, spoken point and question to the original paper.
---

Read `/input/task.md`, `/input/case.json`, the full paper and any template. Note the required audience, page count, speaking time and Q&A. Use `/app/work` for the plan and `/app/output` for the actual files.

Give each slide one question or claim. Move from problem to design, decisive evidence, limits and takeaway in a sequence the audience can follow. Attach a specific paper page, figure, table or section to every result. Keep the author's comparison conditions and uncertainty. Budget time by page and put the spoken explanation and transition in notes. Prepare likely questions with answers grounded in the same source; if the source cannot answer, say so. In the plan, `evidence` refers to paper locations, while `page` is the destination PowerPoint slide number.

Write the JSON plan described in `README.md` with `required_slides`, page `seconds`, `notes`, `transition` and source map. Build with `python /skills/weekly-skill/slides.py build /app/work/plan.json /app/output/talk.pptx` and the supplied `--template` if present. Render to actual PDF/PNG with `slides.py render`. Check slide count, total speaking time, page references, legibility and answer support. Revise the plan and rebuild if a page cannot be presented in its allotted time.

Return the editable plan, PPTX, preview and `result.json` using the case's exact keys and `case_id`. Record missing evidence and rendering limitations. The example is synthetic. Requires python-pptx, Pillow and an Office PDF renderer.
