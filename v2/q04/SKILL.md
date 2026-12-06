---
name: source-grounded-apparatus-route
description: Draw editable experimental apparatus and technical routes from actual components, ports, flow and step dependencies — with stage bands, milestone markers and a self-check gate.
---

Read `/input/task.md`, `/input/case.json`, the methods and the original apparatus or route figures. Work in `/app/work`; final files and `result.json` go in `/app/output` with the exact case fields.

For an apparatus, list each real component's role and the documented physical, optical, electrical or data connection. Add typed ports only where the source supports them. For a technical route, list steps, inputs, outputs, branches and actual dependencies. Draw arrows in the direction of material, signal or task flow. Do not invent a connection because two components are nearby in a photograph. Record unreported wiring or settings as uncertainty.

## Build the model

Write an evidence-linked JSON model (see `README.md`, copy `example.json`), then:

```
python /skills/weekly-skill/figure.py /app/work/model.json /app/output
python /skills/weekly-skill/figure.py --check /app/output
```

`figure.py` recomputes the layout from the graph on every run and writes `figure.svg` (text stays editable), `figure.pdf`, `figure.png`, `figure-model.json`, `figure-audit.json` and `figure-manifest.json`.

Use the model fields the case actually needs instead of flattening everything into one row of boxes:

| Field | Use |
|-|-|
| `nodes[].shape` | `rounded` default, `square` for fixed equipment, `diamond` for a decision/milestone, `pill` for a sample or deliverable |
| `nodes[].subtitle` | capacity, temperature, concentration or other reported condition |
| `nodes[].stage` | which stage band the step belongs to |
| `stages[]` | technology-route bands (`label`, `from_rank`, `to_rank`) — makes phase order readable without extra prose |
| `edges[].kind` | `flow`, `sequence`, `dependency`, `signal`, `feedback`, `inhibition`, `association`; each gets its own colour and arrow head |
| `edges[].flow` | reported rate/amount shown on the arrow (`5 mL/min`, `12 V`) |
| `edges[].label` | condition or branch name (`pass`, `if T > 80 °C`) |
| `orientation` | `lr` for process routes, `tb` for top-down hierarchies |
| `layout` | `lanes` puts one horizontal lane per `group` — the default for apparatus and multi-stream process flows; `layered` keeps a single left-right route; `quad` gives four stage panels when the figure is a graphical abstract |

Branches, loops and feedback are supported: cyclic subgraphs are collapsed into one layer so the drawing still terminates, and a returned edge is drawn as a dashed feedback arrow. For genuine apparatus geometry with ports and fittings, build the component as an editable vector and connect only source-supported ports — then keep the model beside it so the geometry change is auditable.

To demonstrate reuse, copy the model, make one source-backed change (a component, a flow rate, a dependency), regenerate to a second directory and keep both previews. For an edit of a supplied native diagram, preserve untouched objects and save the updated source separately.

## Self-check before publishing

`--check` verifies artifact hashes against the manifest, that the SVG still contains real text, and that every node carries a source locator. Then open both exports and walk each line end to end: junction placement, arrow direction, flow type, label clearance, numbering, symbol meaning, and whether any edge was drawn that the material does not support. A hash match proves provenance, not correctness.

## Report

Return actual SVG, PDF, PNG, the model and the change record. `result.json` uses the supplied `case_id` and all original output fields; mark missing topology, uncertain ports and render failures accurately instead of filling the gap.

`example.json` is synthetic. Requires Python 3.10+ and Matplotlib 3.8+.
