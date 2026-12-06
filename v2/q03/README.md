# Evidence-linked figure interface

The input is a UTF-8 JSON object with `title`, `nodes` and `edges`. A node has a unique `id`, visible `label` and a source locator (`source`, such as `paper.pdf PDF p.4, Fig.2B`). Optional `group`, `shape` and `order` guide display. An edge has `from`, `to`, `kind`, `source` and optional `label`. Kinds include `activation`, `inhibition`, `association`, `transport`, `physical`, `signal`, `dependency` and `sequence`. Use `association` for evidence without causal direction. The numbering beside lines maps to the printed relation key.

Run `python figure.py model.json output-dir` using Python 3.10+ and Matplotlib 3.8+. It writes `figure-model.json`, editable `figure.svg`, `figure.pdf`, `figure.png`, and `figure-audit.json`. The audit includes item sources and computed positions. The layout derives from the current nodes and edges each run. For a source change, update the JSON and rerun; review the new PNG. The JSON is an edit model, while SVG text and geometric objects are editable individually.

The script does not decide scientific facts, resolve contradictory evidence, or certify page-specific output contracts. Read the supplied case first, inspect source figures, and write `result.json` using its actual keys. Use an SVG/native editor for a requested localized edit of an existing artwork. Distinguish a missing source from an ambiguous interpretation and a failed export.

`example.json` is a synthetic interface example, not a benchmark answer. Invoke `python figure.py example.json demo` to test the installation.
