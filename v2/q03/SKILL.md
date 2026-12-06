---
name: biological-mechanism-from-evidence
description: Draw an editable biological mechanism or pathway from supplied primary evidence with correct direction, compartments and relation meaning.
---

Read `/input/task.md`, `/input/case.json` and the real source PDF or attachments. Use `/app/work` for scratch and `/app/output` for final files. Match the case's output contract exactly.

First identify the organism, cell type, genotype and treatment for each claimed relation. Read the actual Results and figure captions, and view panels used as evidence. Separate gene, protein, complex, location and phenotype; use distinct nodes when the paper does. Draw only relations supported under the stated conditions. A measured association is not a direct activation; an inferred link must be labelled as inferred. Use an inhibition bar only for documented negative regulation. Preserve cycles rather than inventing a false linear sequence.

Write a compact evidence-linked model per `README.md`. Use `figure.py` for supported relation topologies; it recomputes positions and exports editable SVG, PDF and PNG. When actual subcellular geometry or a membrane crossing matters, draw that geometry explicitly in a native vector editor rather than treating a generic group label as a compartment. Use separate panels or a focused second figure if one graph becomes crowded. For an edit of a supplied native source, copy and revise that source while retaining the rest of the drawing.

Review the rendered PNG at full size. Verify every direction, compartment, relation type and source locator against the original paper. Write `/app/output/result.json` using the exact `case_id` and output keys, with files, evidence, change record, status and unresolved interpretations. Do not call an unsupported edge complete.

`example.json` is synthetic. Requires Python 3.10+ and Matplotlib 3.8+ from the scientific environment.
