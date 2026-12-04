# Reproducible, evidence-linked diagram renderer

The Skill reads original research materials and writes a diagram model. `render.py` turns that model into an editable SVG, PNG and PDF. The SVG keeps text, each node, typed connections, labels, categories and compartments separately editable. The JSON model is the source for programmatic edits and re-layout. The bundled example is synthetic and illustrates the interface.

```sh
python3 render.py example.json /tmp/diagram-example
```

The renderer requires Python 3.10 or newer and uses only the standard library. PNG and PDF previews require a local Chromium-compatible browser. It discovers Chromium, Chrome, Edge or common Playwright browser installations. Set `CHROMIUM_PATH` or pass `--browser /path/to/chromium` for another installation. `pdfinfo` and `pdffonts`, if present, add an actual page count, printed page size and font inspection. Use `--svg-only` to create a first editable source while proceeding to render previews. The default PNG metadata is 192 dpi. Pass `--dpi 300` when the brief requires higher raster resolution. Direct previews use browser RGB. CMYK, TIFF, EPS, precise physical page dimensions and a specified font require independent checks using local publishing tools and the submission instructions.

## Model

| Key | Meaning |
| --- | --- |
| `case_id`, `title` | Exact case identifier and evidence-grounded figure title |
| `language` | Use `zh` for Chinese legend and notes headings |
| `font` | Optional font family to try before the default CJK and sans-serif fallbacks |
| `groups` | `id`, `label`, optional numeric `order`, and `source`. Groups form labeled bands and independently constrain node placement |
| `categories` | `id`, `label`, hex `color`, optional `shape` (`rounded`, `square`, `pill`), and `source`. The renderer derives the visible legend from categories actually used |
| `nodes` | `id`, `label`, `source`, optional `caption`, `kind`, `aliases`, `group`, `category`, numeric `order`, `symbol`, and `ports` |
| `edges` | `id`, `source` and `target` node IDs, `kind`, `evidence`, optional `label`, `qualifier`, `from_port`, and `to_port` |
| `legend_labels` | Optional mapping from relation kinds to actual legend wording in the desired language |
| `encoding` | Optional documented numeric color scale for nodes with `value` |
| `uncertainty` | Real unresolved caveats, one per list item |

Stable IDs use ASCII letters, digits, dots, underscores or hyphens and begin with a letter. Claim locators may be strings or structured records with fields such as `file`, `page`, `section`, `figure`, `panel`, `cell` and `quote`. Preserve exact units and evidence qualifiers in captions or labels. Record the smallest useful supported claim. Categorical style encodes the meaning declared by the case, and quantitative values remain editable text. For quantitative area or line width, the Skill must supply a separately verified data-driven panel and its scale.

For a numeric color scale, set `encoding` to an object with the evidenced `name`, `unit`, `source` and 2–9 `bins`. Each bin has a unique `id`, an explicit `min` and `max`, and a hex `color`. The first `min` and last `max` can be `null` for open ends. Interior bins must be contiguous. A number exactly on a threshold belongs to the higher bin. The chosen `value` and its locator belong on the node. A single node with a `value` cannot also encode a categorical value with `category`. The renderer generates the legend and readable observed value from the same model used to assign colors. Changing a node value with `--edits` updates the category. Keep the source that established both the bin thresholds and the individual reported value.

Relation kinds include `dependency`, `sequence`, `activation`, `inhibition`, `binding`, `association`, `modification`, `transport`, `feedback`, `physical`, `material`, `energy`, `signal`, `optical`, `electrical`, `thermal`, `fluid`, `data`, `mechanical`, `gas`, `sample`, `waste`, and `uncertain`. Reserve `uncertain` for a proposed direction with explicit uncertainty. Use `association` for supported but directionless links. Known inhibition in a feedback loop still uses `inhibition`. Nodes with `kind: gene` use italics. Other node labels retain their supplied presentation.

Reusable apparatus symbols are `source`, `reservoir`, `pump`, `valve`, `junction`, `chamber`, `detector`, `controller`, `collector`, `filter`, `heater`, `lens`, `sample`, `waste`, and `instrument`. Symbols add an editable schematic representation independent of port configuration. A port record uses `id`, optional `label`, `side` (`left`, `right`, `top`, `bottom`), `direction` (`in`, `out`, `both`), and `flow`. `flow` is one of the listed connection media from `material` through `waste`. A flow connection against a port direction, into an incompatible medium or to an unknown port fails with its edge ID. A join is a distinct source-backed node so it remains visible where shared paths or crossings would otherwise appear ambiguous. Port titles remain inspectable in SVG.

## Edits and output

An optional edit file is a JSON list of operation objects. Run the same model again with `--edits edits.json` into a new output folder. For example, `[{'section':'nodes','id':'sample','action':'update','fields':{'label':'Revised sample label'}}]` with JSON double quotes changes only the referenced model entry. Supported actions are `add`, `update` and `remove`. Each change records the affected entry before and after. An edge whose endpoint is removed requires explicit removal or reconnection in the same edit. For a supplied third-party SVG, use its actual element IDs and retain the original asset. This command works on its own JSON model.

The result directory contains `diagram.svg`, `diagram.json`, `diagram-audit.json`, and verified `diagram.png` and `diagram.pdf` when the renderer is available. The SVG uses serializable editable geometry and named layers. Claim locators and typed relations are recorded both in the SVG element metadata and in the audit. Dependencies determine columns. Cyclic edges are routed independently. The router reserves node and title bounds before drawing and gives labels separate space or records them in the connection notes. Use focused panels for dense graphs. Check the diagram visually as well as in the audit, especially direction, legibility, segregation of compartments and whether a crossing could be mistaken for a junction. The Skill fills `/app/output/result.json` from the exact runtime schema of each case.
