---
name: biological-mechanism-from-evidence
description: Turn supplied biological results into an editable pathway diagram with explicit entity types, compartments, interaction semantics and source-backed edges.
---

Read the actual `/input/task.md`, `/input/case.json`, primary paper and any starting figure. Honor its output contract, organism, cell type, condition and requested edit. Use `/app/work` for models and `/app/output` for final artifacts. Save a truthful partial result early if material is missing.

First make a small claim table: **entity → source → identity/type → compartment → condition**, then **interaction → direction/target → assay evidence → strength**. Read Results, methods and figure captions, and inspect the relevant panels. Resolve gene versus protein, individual versus complex and same-name ambiguity. A phenotype or correlation is not itself a molecular interaction. Treat direct binding, modification, regulation, transport and observed association differently. Record conflicts or absent direction instead of inventing arrows. Keep branches, cycles and separate experimental conditions when the paper supports them.

Choose the smallest diagram that answers this case. For an ordinary pathway topology, write the JSON model in `README.md` and run `python /skills/weekly-skill/figure.py /app/work/model.json /app/output`. The renderer derives layout from current nodes and edges, groups documented compartments, adds a relation key and exports editable SVG plus PDF/PNG. Its audit contains node/edge IDs and source locators. If membrane geometry, molecular shape or an existing editable artwork is central, use a native vector editor for that figure and retain the same evidence table; the helper does not pretend to draw realistic cellular anatomy. Preserve untouched content when editing a supplied source.

Inspect the actual render at final size against the paper: every entity name, condition, compartment, direction, edge endpoint and legend symbol must match the evidence table. Split an overcrowded model into source-linked panels. For an association without causal direction use an undirected line; show an unsupported relation only as an explicitly uncertain interpretation if the task requires it. Do not present inferred links as measured links. Return `result.json` with the exact `case_id` and original output fields, actual editable and preview paths, claim-to-source mapping, change record, status and unresolved ambiguities.

`example.json` is synthetic interface data. Python 3.10+ and Matplotlib 3.8+ are required; no paper-specific answers are bundled.
