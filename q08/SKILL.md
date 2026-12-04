---
name: plan-evidence-led-academic-talk
description: Organize evidence into an editable academic PowerPoint talk for a particular audience, objective, slide count and time budget, with speaker notes and source-backed questions and answers. Use for defense, lab meetings, research reviews, and briefing rehearsal.
---

# Organize an academic talk

1. Read `/input/task.md`, `/input/case.json`, the full source and the real template. Record audience and prior knowledge, what that audience should understand or decide, allotted talk/Q&A time, exact page count, tone and language. Keep the requested output contract open. Use `/app/work` for working material and `/app/output` for the final artifacts.
2. Draft at most one central message for each main page. Order the pages so each result answers an established question. Allocate space in proportion to purpose. For a lab meeting show the decision, evidence gap and next step. For a defense connect method choice to controls and limits. For a cross-disciplinary group define unfamiliar terms before their first use. For a review put the key decision and support early. Preserve the claim strength of the paper.
3. Attach every result, number and figure to a source id with exact location, preserving axes, units, captions and qualifications. Prefer one decisive figure or table to repeated bullet summaries. State any scientific issue unresolved by the supplied evidence. Use the same evidence id for that claim in preview notes and Q&A.
4. Write notes that describe the spoken explanation and transitions. Give dense result slides enough time. Set `duration_seconds` and optional `qa_seconds`; optionally specify seconds on every slide. Put likely questions and evidence-based answers in `qa` with page references. Include checks of baselines, scope, alternate explanations or uncertainty where scientifically relevant. Label unsupported answers as open rather than supplying a new claim. Keep optional backup slides out of the main spoken time.
5. Write a `purpose: "report"` plan using `METHOD.md`. Run `deck.py build`, inspect the allocated times in the report, and rehearse by reading notes at the requested pace. Redistribute time or simplify pages that cannot be explained. Render and inspect all pages. Fix view or source problems without adding pages or changing the talk objective.
6. Save the editable deck, rendered previews and source-bound plan or report. Write `result.json` with all exact fields from the task, the original `case_id`, a page-to-source map, timing, Q&A relevant to the given audience and any actual uncertainty.

Read `METHOD.md` for dependencies, plan and preview commands. Use `example.json` only as an interface example.
