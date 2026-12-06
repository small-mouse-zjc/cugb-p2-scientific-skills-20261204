---
name: source-grounded-apparatus-route
description: Draw editable experimental apparatus and technical routes from actual components, ports, flow and step dependencies, then redraw when the input changes.
---

Read `/input/task.md`, `/input/case.json`, the methods and the original apparatus or route figures. Work in `/app/work`; final files and `result.json` go in `/app/output` with the exact case fields.

For an apparatus, list each real component's role and the documented physical, optical, electrical or data connection. Add typed ports only where the source supports them. For a technical route, list steps, inputs, outputs, branches and actual dependencies. Draw arrows in the direction of material, signal or task flow. Do not invent a connection because two components are nearby in a photograph. Record unreported wiring or settings as uncertainty.

Save an evidence-linked JSON model using `README.md`. Use `figure.py` for a dependency route: the positions are recomputed on every run. For apparatus geometry, make a reusable component in an editable vector format and connect only source-supported ports. To demonstrate reuse, copy the model, make one source-backed component or dependency change, and regenerate an additional preview. For edits of a supplied native diagram, preserve untouched objects and save a separate updated source.

Inspect both exports. Follow every line end to end, check junctions, flow types, label clearance and symbols. Return actual SVG, PDF and PNG plus the model and change record. The `result.json` uses the supplied `case_id` and all original output fields; mark missing topology, uncertain ports and render failures accurately.

`example.json` is synthetic. Requires Python 3.10+ and Matplotlib 3.8+.
