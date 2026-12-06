---
name: evidence-led-graphical-abstract
description: Make an editable graphical abstract that links one paper's question, method and strongest result without overstating the evidence.
---

Read the entire work order, case JSON and original paper in `/input`. Use `/app/work` for intermediate material and `/app/output` for the requested final files. Retain the exact output contract and `case_id`.

Reduce the paper to three to five visual beats: question or context, actual method or comparison, measured result, and bounded interpretation. Choose a result from the Results or data table and verify any value, denominator, unit, cohort and direction. Read figure captions and inspect the visual page. Use a conceptual arrow for reading order, and reserve causal arrows for demonstrated mechanisms. Each visible scientific claim needs a source locator.

Choose a visual representation that suits the paper's strongest evidence: an actual measured comparison, a mechanism, or a method-to-result sequence. Use a real plot or image when it carries evidence better than a box of text. The optional `figure.py` helper in `README.md` is for source-linked node sequences and exports editable SVG and PDF/PNG previews. If the task supplies an editable starting abstract, revise the source in place and preserve unrequested elements.

Inspect the complete graphic at final physical size. Check the read order, labels, contrast and every quantified statement against the article. Keep unresolved interpretation in the audit instead of showing it as a finding. Write `/app/output/result.json` with the case's exact keys, source locations, artifacts, modifications, status and uncertainty.

`example.json` is synthetic. Requires Python 3.10+ and Matplotlib 3.8+.
