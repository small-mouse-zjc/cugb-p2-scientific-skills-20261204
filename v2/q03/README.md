# Biological Pathway Model

Use `python pathway.py model.json output-dir`. The model has `entities` and `relations`, not generic nodes and arrows. Each entity needs an id, label, type (`gene`, `protein`, `complex`, `cell`, or `phenotype`), compartment, and source `evidence`. Each relation needs an id, source, target, biological `kind`, and evidence. Supported kinds are `activation`, `inhibition`, `binding`, `modification`, `transport`, `association`, and `hypothesis`.

Relations are directed by default except binding and association; set `directed: false` when the source does not establish direction. The renderer never invents missing links. It ranks directed dependencies, groups entities into explicit compartments, and produces editable `pathway.svg`, `pathway.pdf`, `pathway.png`, `pathway-model.json`, and `pathway-audit.json`. The audit lists relation semantics, evidence, uncertainty and computed positions.

Read the actual paper and task first. Do not turn correlation into activation, infer an intermediate node, or use a familiar biological label as evidence. Inspect arrows, inhibition bars, compartments and label collisions in the exports. Create `result.json` from the original contract. The example is synthetic only. Requires Python 3.10+ and Matplotlib.
