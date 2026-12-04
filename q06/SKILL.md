---
name: paper-to-evidence-deck
description: Turn a research paper, article, or study into an editable academic PowerPoint with a specified template, evidence per slide, speaker notes, and rendered previews. Use for paper presentations, journal clubs, and full-paper research briefings.
---

# Paper to PowerPoint

1. Read `/input/task.md`, `/input/case.json`, the actual full source, and the template. Read the task's output contract for field names and required files. Use `/app/work` for intermediate files. Finish in `/app/output`. For a local invocation use the corresponding user paths.
2. Run `deck.py paper-index` for each PDF. Read the whole paper in sections. Cross-check candidate captions on the rendered page. For scans OCR relevant pages, then verify figures and numbers visually. Track a source id, printed label and PDF page separately. Use primary-text numbers with their comparator, measurement unit, statistic and test context. Distinguish measured, simulated, third-party, and proposed results.
3. Write the study's central contribution in one sentence. Plan a bounded question, method choice, two or three decisive results as time permits, one boundary, and a conclusion. Make page titles the specific evidence-supported claims. For a result, give the finding, the comparison and its conditions. Move secondary details into notes or a requested appendix. Keep method and display figures distinct from data evidence.
4. Bind every scientific claim and visual to an evidence id in the plan. Inspect and crop actual paper figures with `deck.py crop`, retaining axes, units, legends, subpanel letters and uncertainty indicators. Build tables or charts natively only from verified values. Use actual printed figure numbers in captions. Put clear explanation, how to read the figure and the next transition in notes.
5. Use the plan structure in `METHOD.md`. Inspect actual template layouts, run `deck.py build` with `--template`, and render using `deck.py render`. Use the selected template without requiring the user to edit it. Fix any partial page by tightening its claim or changing the slot while preserving scientific conditions, source context and exact requested page count.
6. Inspect every preview. Compare figure labels and note alignment with the original. Recheck report page bindings and actual output files. Populate the task-specific `result.json` with `case_id`, all required fields, actual artifacts, original source locations and any gaps. The tool report can support this step.

Read `METHOD.md` for dependency, plan and preview commands. Use `example.json` only as an interface example.
