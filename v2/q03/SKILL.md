---
name: evidence-linked-biological-pathway
description: Build an editable biological mechanism or pathway figure from source-backed entities, compartments, and explicitly typed relations.
---

Read `/input/task.md`, `/input/case.json`, and the actual source material before drawing. Work in `/app/work`; place final SVG/PDF/PNG, the retained model, audit and `result.json` in `/app/output`. The source text and figure captions determine scientific facts; do not fill gaps from pathway memory.

Extract a relation table before rendering. For each entity record exact label, type, compartment, source locator and confidence. For each relation record endpoints, interaction kind, direction, condition and evidence. Use `association` for evidence without causal direction and `hypothesis` for a proposed relation; never draw an arrow solely because two entities are mentioned in one sentence. Keep isoforms, species and cell types distinct. Contradictory or missing evidence belongs in uncertainty, not in a guessed edge.

Use the bundled `pathway.py` model with `entities` and `relations` as described in `README.md`. Run `python /skills/weekly-skill/pathway.py /app/work/model.json /app/output`. The script computes layout from the current topology and compartments and emits editable vector exports plus an audit that maps every visible entity and relation to evidence. It does not decide whether an interpretation is biologically valid.

Inspect the rendered PNG/PDF for direction, inhibition bars, non-directed links, compartment labels, crossing lines, duplicated names and clipping. Check that every visible item has evidence and that a proposed relation is visibly marked. Record sources, uncertainty and changes. Return the original `case_id` and every original `output_contract` field in `/app/output/result.json`; report partial status honestly when a source or export is unavailable. `example.json` is synthetic and not a formal answer.
