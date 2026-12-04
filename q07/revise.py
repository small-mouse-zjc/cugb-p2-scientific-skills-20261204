"""Apply guarded slide-object changes to an editable PowerPoint in one pass."""

import argparse
from copy import deepcopy
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from deck import Box, add_visual, canvas_for, digest, load_presentation
from deck import read_json, render_deck, required_text, shape_box, write_json


def verify_original_text(shape, edit):
    expected = edit["before"]
    if not isinstance(expected, str) or shape.text != expected:
        raise ValueError(f"{shape.name!r} text has changed from the declared starting value")


def apply_edit(slide, plan, base, canvas, evidence):
    page = plan["page"]
    kind = plan["type"]
    evidence_id = plan["evidence"]
    if evidence_id not in evidence:
        raise ValueError(f"Slide {page}: undefined source id {evidence_id!r}")
    summary = {"page": page, "type": kind, "evidence": evidence_id, "reason": plan["reason"]}
    required_text(plan["reason"], f"slide {page} change reason")
    if kind == "notes":
        frame = slide.notes_slide.notes_text_frame
        if frame is None or frame.text != plan["before"]:
            raise ValueError(f"Slide {page}: notes differ from the declared starting text")
        required_text(plan["after"], f"slide {page} notes")
        frame.text = plan["after"]
        return dict(summary, before=plan["before"], after=plan["after"])
    if kind == "text":
        shape = next((item for item in slide.shapes if item.shape_id == plan["shape_id"]), None)
        if shape is None or not shape.has_text_frame:
            raise ValueError(f"Slide {page}: target shape is missing or lacks a native text frame")
        verify_original_text(shape, plan)
        required_text(plan["after"], f"slide {page} replacement")
        frame = shape.text_frame
        first = frame.paragraphs[0]
        template_paragraph = first._p
        original_properties = deepcopy(template_paragraph.pPr)
        original_run = deepcopy(first.runs[0]._r.rPr) if first.runs else None
        if "box_pt" in plan:
            replacement_box = Box(*map(float, plan["box_pt"]))
            if not replacement_box.inside(canvas) or not replacement_box.w > 0 or not replacement_box.h > 0:
                raise ValueError(f"Slide {page}: new text box lies outside the slide")
            overlaps = [item.name for item in slide.shapes if item.shape_id != shape.shape_id
                        and replacement_box.intersects(shape_box(item), -1) and item.has_text_frame
                        and item.text.strip()]
            if overlaps:
                raise ValueError(f"Slide {page}: new text box overlaps {', '.join(overlaps)}")
            shape.left, shape.top, shape.width, shape.height = replacement_box.pptx_args()
        frame.clear()
        frame.word_wrap = True
        for index, line in enumerate(plan["after"].splitlines()):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            if original_properties is not None and paragraph._p.pPr is None:
                paragraph._p.insert(0, deepcopy(original_properties))
            run = paragraph.add_run()
            if original_run is not None:
                run._r.insert(0, deepcopy(original_run))
            run.text = line
        return dict(summary, shape_id=plan["shape_id"], before=plan["before"], after=plan["after"],
                    box_pt=shape_box(shape).to_list())
    if kind == "add_visual":
        visual = dict(plan["visual"], evidence=evidence_id)
        if visual["type"] not in {"chart", "image", "table"}:
            raise ValueError(f"Slide {page}: unsupported visual")
        box = Box(*map(float, plan["box_pt"]))
        if not box.inside(canvas) or not box.w > 0 or not box.h > 0:
            raise ValueError(f"Slide {page}: visual box lies outside the slide")
        occupied = [item.name for item in slide.shapes if box.intersects(shape_box(item), -1)
                    and (not item.is_placeholder or not item.has_text_frame or item.text.strip())]
        if occupied:
            raise ValueError(f"Slide {page}: visual box overlaps {', '.join(occupied)}")
        placed = add_visual(slide, (None, box, None), visual, base, {}, {})
        placed["visual_type"] = placed.pop("type")
        return {**summary, **placed}
    raise ValueError(f"Slide {page}: unknown edit type {kind!r}")


def revise(original, plan_file, output, preview_dir=None):
    if original.resolve() == output.resolve():
        raise ValueError("The revised file must have a separate path")
    plan = read_json(plan_file)
    evidence = plan["evidence"]
    for key, item in evidence.items():
        required_text(item.get("source"), f"{key} source")
        required_text(item.get("locator"), f"{key} locator")
    edits = plan["edits"]
    if not edits:
        raise ValueError("Provide at least one targeted edit")
    prs = load_presentation(original)
    size = canvas_for(prs)
    page_count = len(prs.slides)
    if plan.get("required_slides", page_count) != page_count:
        raise ValueError("Revisions preserve the original number of slides")
    report = []
    for item in edits:
        page = item["page"]
        if type(page) is not int or not 1 <= page <= page_count:
            raise ValueError(f"Invalid original page {page!r}")
        report.append(apply_edit(prs.slides[page - 1], item, plan_file.parent, size, evidence))
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)
    with ZipFile(original) as prior, ZipFile(output) as current:
        existing = set(prior.namelist()) & set(current.namelist())
        updated = sorted(name for name in existing if prior.read(name) != current.read(name))
        added = sorted(set(current.namelist()) - existing)
        removed = sorted(set(prior.namelist()) - existing)
    output_report = {
        "status": "needs_visual_review", "slide_count": page_count,
        "start_sha256": digest(original), "revised_sha256": digest(output),
        "evidence": evidence, "changes": report,
        "modified_package_parts": updated, "added_package_parts": added, "removed_package_parts": removed,
        "identical_package_parts": len(existing) - len(updated),
    }
    report_path = output.with_suffix(".report.json")
    write_json(report_path, output_report)
    if preview_dir:
        output_report["preview"] = render_deck(output, preview_dir)
        write_json(report_path, output_report)
    return report_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview-dir", type=Path)
    options = parser.parse_args()
    print(revise(options.original, options.plan, options.output, options.preview_dir))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, IndexError, RuntimeError, BadZipFile) as exc:
        print(f"PowerPoint revision: {exc}", file=sys.stderr)
        raise SystemExit(1)
