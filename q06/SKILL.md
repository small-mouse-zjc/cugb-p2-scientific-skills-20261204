---
name: paper-to-evidence-deck
description: Turn a research paper, article, or study into an editable academic PowerPoint with a specified template, evidence per slide, speaker notes, and rendered previews. Use for paper presentations, journal clubs, and full-paper research briefings.
---

# Paper to PowerPoint

1. Read `/input/task.md`, `/input/case.json`, the actual full source, and the template. Read the task's output contract for field names and required files. Use `/app/work` for intermediate files. Finish in `/app/output`. For a local invocation use the corresponding user paths.
2. Read or extract the full scientific text, then locate decisive figures or tables by citation and verify the relevant visual pages. `deck.py paper-index` is an optional shortcut for PDFs without searchable accompanying text, and scanned pages may need OCR. Track a source id, printed label and PDF page separately. Use primary-text numbers with their comparator, measurement unit, statistic and test context. Distinguish measured, simulated, third-party, and proposed results.
3. Write the study's central contribution in one sentence. Plan a bounded question, method choice, two or three decisive results as time permits, one boundary, and a conclusion. Make page titles the specific evidence-supported claims. For a result, give the finding, the comparison and its conditions. Move secondary details into notes or a requested appendix. Keep method and display figures distinct from data evidence.
4. Bind every scientific claim and visual to an evidence id. Choose a single decisive readable plot or table when sufficient. Crop only selected paper figures with `deck.py crop`, retaining axes, units, legends, subpanel letters and uncertainty indicators. Inspect the extracted image before building slides. Check the bottom axis of every included panel and exclude adjacent article columns; expand the crop if any panel is cut. Name exactly the displayed panel range in the caption. Native tables and charts use verified values only. Put how to read the figure and the next transition in notes.
5. Inspect the requested template if supplied. Build the first complete deck promptly with `deck.py build PLAN OUTPUT.pptx --preview-dir PREVIEWS` and add `--template TARGET` when applicable. Use the plan structure in `METHOD.md`. Immediately write the task-specific `result.json` with its exact `case_id` and keys. Record the first actual artifacts and remaining checks as a partial result.
6. Review every preview and update the report and result with verified artifacts, original source locations and any remaining gaps. Fix a poor page by tightening its claim or changing the slot while preserving scientific conditions, source context and the exact page count.

Read `METHOD.md` for dependency, plan and preview commands. Use `example.json` only as an interface example.
