# Editable research presentation tools

Use Python 3.10 or newer and the open-source PyPI packages in `requirements.txt`. In the evaluation runtime prefer the installed tools. If imports fail and environment policy permits dependency installation, run `python -m pip install -r requirements.txt` in an isolated writable environment. An actual LibreOffice executable (`soffice`) performs headless export on Linux. If a local PowerPoint export is available, export there and run `audit` on the resulting PDF.

From this package directory, run the commands below with your actual paths.

```sh
python deck.py paper-index sources/paper.pdf work/paper-index.json
python deck.py inspect sources/template.pptx work/template-index.json
python deck.py build plan.json output/talk.pptx --template sources/template.pptx --preview-dir output/previews
```

`paper-index` records text, detected caption candidates, physical PDF page number, media dimensions and source hash. Page coordinates are points, with origin at the top left as used by PyMuPDF. For a crop verified on the actual paper page, run `python deck.py crop sources/paper.pdf 3 work/figure.png 80 140 510 398 --dpi 220`. Keep its coordinate record and verify the visual after extraction. A detected caption is a location suggestion and still requires reading the actual page. For encrypted or scanned files use the runtime-approved access or OCR path and record anything unreadable.

`inspect` records the native canvas, master/layout paths, names, scoped theme, native placeholder index, type, size, geometry and effective margins when exposed. Layout ids are strings such as `1.4`, for master 1, layout 4. `build` retains the supplied template's actual master and theme, opens `.potx` as its presentation equivalent, drops template example slides and adds slides made against selected native layouts. It first looks for readable native title and body slots, then fits content and visuals against available template geometry. It adds editable contained pictures, tables or charts. Open every preview because fonts and example artwork may have rules beyond native slot properties. Fallback text boxes inherit theme defaults when supported but do not have placeholder identity. The report identifies them.

## Plan fields

- `slides[]` contains `role`, `title`, `body` (array of short paragraphs or points), `notes`, `evidence` (array of source ids), and optional `transition`, `visuals`, `layout`, `seconds`, `starting_page`, `changes`, `uncertainty`. Use roles suitable for the task. Default time weights exist for `cover`, `problem`, `method`, `result`, `limits`, `conclusion`, and `backup`.
- `evidence` maps each id to `source` and `locator`. For a paper, keep actual file version, PDF page number and printed figure, table or section label together. Optional extra fields such as `quote`, `conditions`, `evidence_type`, `uncertainty` and `checks` stay in the report.
- A visual has `type`, `evidence`, and optional `caption`. Images take a `path` relative to the plan or an explicit path. Tables take `rows` arrays. Charts take `chart_type` (`bar`, `column`, `line`, `scatter`), `series`, optional `x_title` and `y_title`. For categorical charts provide a `categories` list and `series` entries with `name` and `values`. For scatter supply entries with `name` and `points` as `[x,y]` pairs. Include units in axis titles and show uncertainty honestly. Use only supported measured or reported values. Native chart styles can be refined against the target theme.
- `required_slides` is optional unless the task fixes the count. Set `duration_seconds` and `qa_seconds` when given. The total of all explicit slide seconds plus Q&A must equal the supplied duration. Otherwise the solver assigns whole seconds by narrative role, favoring methods and results for `audience_type: "expert"` or background for `audience_type: "general"`. `purpose: "report"` requires `qa` with `question`, `answer`, `evidence` source ids and `pages` as 1-based references.
- `audience` and `objective` are retained in the output report and inform content decisions before rendering. When adapting a source deck, record `starting_page` and any material `changes` on each destination page. Keep optional or uncertain claims identifiable in `uncertainty`.

`build` yields a runnable `.pptx` and a `.report.json` with the real deck and template hashes, evidence, page mapping, slot records, actual master/layout verification and unresolved slide failures. No candidate fit produces a partial report even if other usable pages exist. The most useful corrections are shortening text while preserving its conditions, reserving larger slots for evidence and moving details into notes. Re-run to restore the fixed count before marking complete.

Use `--preview-dir` to render the built deck and save the PDF, per-page PNGs and preview audit in one call. When the PPTX already exists, run `python deck.py render output/talk.pptx output/previews`.

## Existing presentations

To migrate the whole deck use `python deck.py extract starting.pptx work/reflow`; this inventories the starting text, picture assets, standard tables, supported single-plot charts, slides and notes as a draft plan. Check the draft against the rendered source, then add accurate titles, roles, clipped-figure decisions, notes and paper evidence. The export is a bridge, not a claim of automatic equivalence. Complex charts, vectors unsupported by Pillow, embedded objects, animation, interactive controls, equation typesetting, precise rich math styles, non-native slide content, hand-set crops and grouped layouts require source-guided handling.

For a local text edit use the following example, replacing IDs and text with values inspected from the original file.

```json
[
  {"page": 2, "shape_id": 3, "before": "label pending", "after": "verified label", "evidence": "paper Results, p. 4", "reason": "Correct the panel label"}
]
```

Run `python deck.py patch starting.pptx edits.json output/updated.pptx`. Set `target` to `notes` for a verified existing notes text span. Match a unique substring within one paragraph. Scope each edit to the smallest span that preserves the text's style. The patch does not add new objects or change geometry. Other OOXML parts are verified by byte comparison. Keep the starting file for rollback. Native charts, tables, external media and whole paragraph/slide edits should use the object type appropriate to the source file with before/after inspection.

## Render and verify

`render` calls LibreOffice with an isolated profile, or native Microsoft PowerPoint on Windows when LibreOffice is unavailable. PyMuPDF creates PNGs from the actual PDF. `audit deck.pptx office-export.pdf output/previews` creates PNGs and checks slide count, drawn text and bounds from an externally exported PDF. Review warnings about missing text visually because text order and ligatures can limit automated extraction. Inspect all pages for layout, overflow, contrast, image aspect ratio, content visibility, footers and color. Compare fonts in `preview.audit.json` with actual template styles and record substitutions. Verify every factual page claim against original inputs. A passing render audit establishes technical checks only. If a screenshot or PDF is unavailable, record partial status and the actual renderer error.

`example.json` is synthetic and demonstrates the interface only. Running `python deck.py build example.json example.pptx` with no template uses the default editable PowerPoint masters and creates a one-slide example plus a page-to-source report. Formal evaluation uses the provided paper or source deck, its target template and its unmodified output contract.
