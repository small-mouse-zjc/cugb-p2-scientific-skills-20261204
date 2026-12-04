# Edit a starting deck in place

This synthetic interface example shows a single guarded text change. Inspect the starting slide and use the exact editable object ID and current text.

```json
{
  "required_slides": 4,
  "evidence": {
    "E1": {"source": "Synthetic demonstration", "locator": "Results paragraph 2"}
  },
  "edits": [
    {
      "type": "text", "page": 2, "shape_id": 3,
      "before": "Previous title", "after": "Verified result title",
      "reason": "Use the actual condition", "evidence": "E1"
    }
  ]
}
```

Run `python revise.py starting.pptx edits.json output/brief.pptx --preview-dir output/previews`. Dependencies are the same as for `deck.py`. Use PowerPoint object IDs and 1-based slide indices.

- A `notes` edit uses the exact original notes text as `before` and the new notes as `after`. A `text` edit replaces the named text frame and reuses the first paragraph and run properties. For a styled sentence with a mix of italic scientific terms, symbols and links, use `deck.py patch` on the smallest exact span to preserve the other runs.
- An `add_visual` edit needs `box_pt: [left, top, width, height]` in points and a `visual` object using the image, table or chart fields in [METHOD.md](METHOD.md). The bounds must be available on the starting slide after earlier edits. Supply source evidence for the object and its caption.
- A `text` edit optionally accepts a new `box_pt` when the work order permits moving or resizing that exact object. Resized boxes automatically measure and reflow replacement text using inherited fonts, a readable size and explicit paragraph spacing. The report records the applied size. Set `fit_text: true` to apply the same check to a replacement in an existing box. Text that cannot fit at the readable minimum is rejected so the content or permitted geometry can be revised. Inspect the rendered text against neighboring tables and charts.

The editable slides, masters, native placeholders and notes stay in the starting presentation. The report records source locations, changed content, the two native file hashes and OOXML parts that the writer changed. Open and inspect the actual pre- and post-edit previews. Make clear which parts and visuals were verified and which require review.
