# Graphical abstract example

This synthetic case shows the helper contract. Place `record.txt` beside `spec.json`.

```text
Synthetic demonstration record
Question. Do two wing shapes differ in tip displacement in the model?
Method. Run the model after setting the same load for the flat and curved shape.
Results. The flat case displaced 4.2 mm and the curved case displaced 3.1 mm.
Limits. The result is specific to the simulated load and the two modeled shapes.
```

```json
{
  "case_id": "synthetic-abstract-demo",
  "title": {"text": "Wing curvature and tip displacement in a matched-load model", "ref": "r"},
  "sources": {
    "q": {"file": "record.txt", "locator": "line 2"},
    "m": {"file": "record.txt", "locator": "line 3"},
    "r": {"file": "record.txt", "locator": "line 4"},
    "l": {"file": "record.txt", "locator": "line 5"}
  },
  "panels": {
    "question": {"claim": {"text": "Does curvature change tip displacement?", "ref": "q"}},
    "method": {
      "claim": {"text": "Use the same load for each model", "ref": "m"},
      "items": [{"text": "Set a common load", "ref": "m"}, {"text": "Run the models", "ref": "m"}],
      "sequence": {"ref": "m"}
    },
    "result": {
      "claim": {"text": "The curved model displaced less", "ref": "r"},
      "comparison": {
        "measure": "Tip displacement", "unit": "mm", "ref": "r",
        "values": [
          {"label": "Flat", "value": "4.2", "ref": "r"},
          {"label": "Curved", "value": "3.1", "ref": "r"}
        ]
      }
    },
    "conclusion": {"claim": {"text": "The result holds for this modeled load", "ref": "l"}}
  }
}
```

Run `python abstract.py spec.json exports`. The directory will contain the text-editable SVG, PDF, PNG, reusable specification and audit. IDs in the audit refer to elements of the SVG. Use a string for any value whose displayed precision matters. Measure, unit and context must be shared across comparison values. Bars are zero-based and accept negative values. Only add method sequence arrows when a source supports that ordering. `language` is `en` or `zh` for the panel labels. Supply `font` when a particular installed font is required, and set `size_mm` and `dpi` from the venue's rules. A long label wraps, and a specification that would force illegibly small text fails with a diagnostic so you can revise it.

To edit a known leaf text node in a supplied SVG, save a JSON array with a change such as `{"id":"headline","text":"Revised claim","expect":"Existing claim","source":"Task change request"}`. Run `python svg_edit.py starting.svg edits.json revised.svg`. Reopen the revised source to render PDF and PNG in the available SVG application. An attribute change uses `attribute` and `value` with `expect`.
