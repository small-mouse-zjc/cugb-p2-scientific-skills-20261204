# Evidence-linked figure interface

The input is a UTF-8 JSON object with `title`, `nodes` and `edges`. A node has a unique `id`, visible `label` and a source locator (`source`, such as `paper.pdf PDF p.4, Fig.2B`). Optional `group`, `shape` and `order` guide display. An edge has `from`, `to`, `kind`, `source` and optional `label`. Kinds include `activation`, `inhibition`, `association`, `transport`, `physical`, `signal`, `dependency` and `sequence`. Use `association` for evidence without causal direction. The numbering beside lines maps to the printed relation key.

Run `python figure.py model.json output-dir` using Python 3.10+ and Matplotlib 3.8+. It writes `figure-model.json`, editable `figure.svg`, `figure.pdf`, `figure.png`, and `figure-audit.json`. The audit includes item sources and computed positions. The layout derives from the current nodes and edges each run. For a source change, update the JSON and rerun; review the new PNG. The JSON is an edit model, while SVG text and geometric objects are editable individually.

The script does not decide scientific facts, resolve contradictory evidence, or certify page-specific output contracts. Read the supplied case first, inspect source figures, and write `result.json` using its actual keys. Use an SVG/native editor for a requested localized edit of an existing artwork. Distinguish a missing source from an ambiguous interpretation and a failed export.

`example.json` is a synthetic interface example, not a benchmark answer. Invoke `python figure.py example.json demo` to test the installation.

## Layout engines

`layout` picks the arrangement without changing the model: `quad` (four panels, one per stage — the natural shape of a graphical abstract), `layered` (one continuous left-right or top-down route) and `lanes` (one horizontal lane per `group`, ordered by dependency rank — for coupled or multi-stream work). The four reading beats are a layout property, so the graphic stays readable when the number of nodes changes.

`../_previews/q05` holds the rendered output of `example.json` (`figure.png`, `figure.pdf`, `figure.svg`, plus its model, audit and manifest), kept outside this directory because only skill resources may ship in the delivered folder. It is the checked artifact, not a mock-up: `python figure.py --check ../_previews/q05` re-verifies every hash, and re-rendering `../_previews/q05/figure-model.json` reproduces the same drawing.

