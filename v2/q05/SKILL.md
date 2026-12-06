---
name: evidence-led-graphical-abstract
description: Make an editable graphical abstract that links one paper's question, method, strongest result and bounded conclusion — as a staged visual sequence with a self-check gate.
---

Read the entire work order, case JSON and original paper in `/input`. Use `/app/work` for intermediate material and `/app/output` for the requested final files. Retain the exact output contract and `case_id`.

Reduce the paper to three to five visual beats: question or context, actual method or comparison, measured result, and bounded interpretation. Choose a result from the Results or data table and verify any value, denominator, unit, cohort and direction. Read figure captions and inspect the visual page. Use a conceptual arrow for reading order, and reserve causal arrows for demonstrated mechanisms. Each visible scientific claim needs a source locator.

## Build the graphic

Choose a representation that suits the paper's strongest evidence: an actual measured comparison, a mechanism, or a method-to-result sequence. Use a real plot or image when it carries evidence better than a box of text.

For a sequenced abstract, write a source-linked JSON model (see `README.md`, copy `example.json`) and run:

```
python /skills/weekly-skill/figure.py /app/work/model.json /app/output
python /skills/weekly-skill/figure.py --check /app/output
```

The layout is recomputed from the graph, so the same model always gives the same graphic. Outputs are `figure.svg` (editable text), `figure.pdf`, `figure.png`, `figure-model.json`, `figure-audit.json` and `figure-manifest.json`.

Map the paper's story onto the model deliberately:

| Model field | How to use it for a graphical abstract |
|-|-|
| `stages[]` | the four reading beats — Question, Method, Result, Conclusion — as background bands, so the reader cannot lose the order |
| `nodes[].shape` | `rounded` for concepts, `pill` for the study system or sample, `diamond` for the decision or the bounded conclusion |
| `nodes[].subtitle` | n, dose, timepoint or effect size that the paper actually reports |
| `edges[].kind` | `sequence` for reading order, `activation`/`inhibition` only for demonstrated mechanisms, `flow` for material or signal movement |
| `edges[].flow` / `label` | measured magnitude, condition or direction — never an invented number |
| `orientation` | `lr` for a left-to-right story, `tb` for a top-down funnel |
| `layout` | `quad` puts each of the four beats in its own quadrant panel — the default for a graphical abstract, since every reader enters at the top left; `layered` keeps one continuous route; `lanes` groups by panel only when the abstract reports parallel experiments |

If the task supplies an editable starting abstract, revise that source in place and preserve unrequested elements rather than redrawing from scratch.

## Self-check before publishing

`--check` verifies artifact hashes, that the SVG keeps real text, and that every node has a source locator. Then inspect the complete graphic at final physical size: read order, label contrast and minimum type size, arrow direction versus the paper's claim, and every quantified statement against the article. Keep unresolved interpretation in the audit instead of showing it as a finding. A hash match proves provenance, not scientific correctness.

## Report

Write `/app/output/result.json` with the case's exact keys, source locations, artifact paths, modifications, status and uncertainty. If the paper does not support a step of the visual story, leave that beat out and say so rather than inventing a bridge.

`example.json` is synthetic. Requires Python 3.10+ and Matplotlib 3.8+.
