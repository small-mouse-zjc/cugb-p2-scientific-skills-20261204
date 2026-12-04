---
name: refit-academic-powerpoint-template
description: Reflow a complete academic PowerPoint deck or paper-based slide plan into an actual target PowerPoint template using inherited masters, layouts, themes, and placeholders. Use for presentation template migration, institutional reformatting, and deck-wide layout adaptation.
---

# Refit slides to an actual PowerPoint template

1. Read `/input/task.md`, `/input/case.json`, the actual starting deck when supplied, the target template, and the underlying science. Collect fixed slide count, audience, timing and control requirements. Work under `/app/work`; deliver actual files in `/app/output` following the exact output contract.
2. Inspect the real target using `deck.py inspect`. Check all masters and layouts, slide size, title/body/object/figure slots, inherited typefaces and theme colors, section styles, footers, page numbering and static design elements. Render template examples when supplied to verify placement, hierarchy, contrast and exceptions that XML alone leaves ambiguous.
3. Run `deck.py extract` on an existing source deck to recover native text, figures, supported editable charts/tables and notes. Keep every original page mapped to its new page and check any object flagged for review. Restore figure captions and data labels from the starting deck or paper. Compare source render for images originally cropped. Use actual source files for complex charts, vector figures, equations, grouped shapes and graphs the extractor cannot faithfully reconstruct. Distinguish source deck evidence of a layout from paper evidence of a claim.
4. Choose a target layout by the role and actual content of each page. Enter exact layout IDs for design-constrained pages where needed. Build and render in one pass with `deck.py build PLAN OUTPUT.pptx --template TARGET --preview-dir PREVIEWS`. It fits native placeholders, selects compatible visual slots and allocates available geometry around occupied areas. Keep inherited fonts and colors where viable. Resolve tight slots by shortening prose or reassigning a layout while retaining scientific conditions and readable type.
5. Save an initial partial `result.json` as soon as the PPTX and migration report exist. Use the exact task schema and `case_id`. Include actual artifacts, page-to-source mappings, native layout and master records, and pending checks.
6. Review every page and its native relationships. Check `layout_part` and `master_part`, placeholders, target aspect ratio, theme, footers, and cover/result/closing roles. Compare paper figure axes, labels, math and captions. Inspect PNG rendering, font mappings, crops and resolution. Update the result with verified artifacts, intentional deviations and objects needing manual treatment.

Read `METHOD.md` for dependencies, plan and preview commands. Use `example.json` only as an interface example.
