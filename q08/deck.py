#!/usr/bin/env python3
"""Build and audit a native research deck using the supplied PowerPoint layouts."""

from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
import zipfile

from lxml import etree
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Pt


EMU = 12700
VISUALS = {"image", "table", "chart"}
HEADS = {"TITLE", "CENTER_TITLE", "VERTICAL_TITLE"}
TEXT = {"BODY", "VERTICAL_BODY", "OBJECT", "VERTICAL_OBJECT", "SUBTITLE"}
PICTURE = {"PICTURE", "OBJECT", "BITMAP", "MEDIA_CLIP", "VERTICAL_OBJECT"}
FOOT = {"FOOTER", "HEADER", "DATE", "SLIDE_NUMBER"}
WEIGHT = {"cover": 0.6, "problem": 1, "method": 1.2, "result": 1.55,
          "limits": 1, "conclusion": 0.85, "backup": 0.0}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest() if path else None


def local_asset(base, value):
    file = Path(value)
    file = file if file.is_absolute() else base / file
    if not file.is_file():
        raise ValueError(f"Missing asset {file}")
    return file


def load_presentation(path=None):
    if path is None:
        return Presentation()
    # Open a POTX as its presentation equivalent with the master graph intact.
    with zipfile.ZipFile(path) as source:
        types = source.read("[Content_Types].xml")
        template = b"application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"
        if template not in types:
            return Presentation(str(path))
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as out:
            for name in source.namelist():
                data = source.read(name)
                if name == "[Content_Types].xml":
                    data = data.replace(template, template.replace(b"template", b"presentation"))
                out.writestr(name, data)
        buffer.seek(0)
        return Presentation(buffer)


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self):
        return self.x + self.w

    @property
    def bottom(self):
        return self.y + self.h

    @property
    def area(self):
        return self.w * self.h

    def intersects(self, box, gap=0):
        return (self.x < box.right + gap and self.right + gap > box.x
                and self.y < box.bottom + gap and self.bottom + gap > box.y)

    def inside(self, canvas, tolerance=1):
        return (self.w > 0 and self.h > 0 and self.x >= -tolerance and self.y >= -tolerance
                and self.right <= canvas.right + tolerance and self.bottom <= canvas.bottom + tolerance)

    def pptx_args(self):
        return tuple(Pt(v) for v in (self.x, self.y, self.w, self.h))

    def to_list(self):
        return [round(v, 2) for v in (self.x, self.y, self.w, self.h)]


def shape_box(shape):
    values = (shape.left, shape.top, shape.width, shape.height)
    if any(v is None for v in values):
        return Box(0, 0, 0, 0)
    return Box(*(v / EMU for v in values))


def canvas_for(prs):
    return Box(0, 0, prs.slide_width / EMU, prs.slide_height / EMU)


def placeholder_type(shape):
    return shape.placeholder_format.type.name


def xml_value(element, xpath, key):
    if element is None:
        return None
    targets = element.xpath(xpath)
    return targets[0].get(key) if targets else None


def resolved_properties(layout, ph):
    """Resolve geometry from python-pptx and default font from layout/master XML."""
    kind = placeholder_type(ph)
    master = layout.slide_master
    base_kind = "titleStyle" if kind in HEADS else "bodyStyle"
    master_shape = next((s for s in master.placeholders
                         if placeholder_type(s) == ("TITLE" if kind in HEADS else "BODY")), None)
    styles = master.element.xpath("./p:txStyles/p:" + base_kind + "/a:lvl1pPr/a:defRPr")
    own = ph.element
    original = master_shape.element if master_shape is not None else None
    run_paths = ("./p:txBody/a:p/a:pPr/a:defRPr", "./p:txBody/a:lstStyle/a:lvl1pPr/a:defRPr")
    runs = [child for node in (own, original) if node is not None for path in run_paths
            for child in node.xpath(path)] + styles

    def property_value(key):
        return next((node.get(key) for node in runs if node.get(key)), None)

    latin = next((ch.get("typeface") for node in runs for ch in node.xpath("a:latin")
                  if ch.get("typeface")), None)
    east = next((ch.get("typeface") for node in runs for ch in node.xpath("a:ea")
                 if ch.get("typeface")), None)
    scheme = next((ch.get("val") for node in runs for ch in node.xpath("a:solidFill/a:schemeClr")), None)
    rgb = next((ch.get("val") for node in runs for ch in node.xpath("a:solidFill/a:srgbClr")), None)
    nominal = float(property_value("sz")) / 100 if property_value("sz") else (28 if kind in HEADS else 19)
    margins = ("lIns", "tIns", "rIns", "bIns")
    margin_defaults = (7.2, 3.6, 7.2, 3.6)
    box_margins = []
    for key, default in zip(margins, margin_defaults):
        value = (xml_value(own, "./p:txBody/a:bodyPr", key)
                 or xml_value(original, "./p:txBody/a:bodyPr", key))
        box_margins.append(float(value) / EMU if value is not None else default)
    return {"nominal_size_pt": nominal, "latin": latin, "east_asian": east,
            "scheme_color": scheme, "srgb": rgb, "margins_pt": box_margins}


def theme_for(master):
    relationship = next((rel for rel in master.part.rels.values() if rel.reltype == RT.THEME), None)
    if relationship is None:
        return {}
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    root = etree.fromstring(relationship.target_part.blob)
    tokens = {}
    for field in ("majorFont", "minorFont"):
        group = root.find(f".//a:fontScheme/a:{field}", ns)
        if group is not None:
            tokens[field] = {"latin": group.find("a:latin", ns).get("typeface"),
                             "ea": group.find("a:ea", ns).get("typeface"),
                             "supplemental": {n.get("script"): n.get("typeface")
                                              for n in group.findall("a:font", ns)}}
    colors = root.find(".//a:clrScheme", ns)
    tokens["colors"] = {etree.QName(node).localname: node[0].get("lastClr", node[0].get("val"))
                        for node in colors if len(node)} if colors is not None else {}
    tokens["name"] = root.get("name")
    return tokens


def all_layouts(prs):
    for master_number, master in enumerate(prs.slide_masters, 1):
        theme = theme_for(master)
        for layout_number, layout in enumerate(master.slide_layouts, 1):
            yield f"{master_number}.{layout_number}", layout, theme


def inspect_presentation(prs):
    canvas = canvas_for(prs)
    layouts = []
    for key, layout, theme in all_layouts(prs):
        layouts.append({
            "id": key, "name": layout.name, "part": str(layout.part.partname),
            "master": str(layout.slide_master.part.partname), "theme": theme,
            "placeholders": [{"idx": p.placeholder_format.idx, "type": placeholder_type(p),
                              "name": p.name, "geometry_pt": shape_box(p).to_list(),
                              "style": resolved_properties(layout, p)} for p in layout.placeholders],
            "design_objects": [{"name": s.name, "geometry_pt": shape_box(s).to_list()}
                               for s in layout.shapes if not s.is_placeholder],
            "master_objects": [{"name": s.name, "geometry_pt": shape_box(s).to_list()}
                               for s in layout.slide_master.shapes if not s.is_placeholder],
        })
    return {"page_size_pt": [canvas.w, canvas.h], "layouts": layouts,
            "slides": [{"page": i, "layout": s.slide_layout.name,
                        "objects": [{"id": p.shape_id, "name": p.name, "text": p.text if p.has_text_frame else None,
                                     "geometry_pt": shape_box(p).to_list()} for p in s.shapes],
                        "notes": s.notes_slide.notes_text_frame.text
                        if s.has_notes_slide and s.notes_slide.notes_text_frame is not None else None}
                       for i, s in enumerate(prs.slides, 1)]}


@lru_cache(maxsize=32)
def font_file(name):
    if not name:
        return None
    executable = shutil.which("fc-match")
    if executable:
        proc = subprocess.run([executable, "-f", "%{family}\n%{file}", name],
                              text=True, capture_output=True, timeout=5, check=False)
        output = proc.stdout.splitlines()
        if len(output) >= 2 and Path(output[1]).is_file():
            return output[1], name.casefold() in output[0].casefold()
    if os.name == "nt":
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as registry:
            index = 0
            while True:
                try:
                    family, location, _ = winreg.EnumValue(registry, index)
                except OSError:
                    break
                index += 1
                if family.split(" (")[0].casefold() != name.casefold():
                    continue
                file = Path(location)
                if not file.is_absolute():
                    file = Path(os.environ["WINDIR"]) / "Fonts" / file
                if file.is_file():
                    return str(file), True
    return None


def font_name(style, theme, text, title):
    east = any(unicodedata.east_asian_width(ch) in {"W", "F"} for ch in text)
    latin = style.get("latin") or ("+mj-lt" if title else "+mn-lt")
    requested = style.get("east_asian") or ("+mj-ea" if title else "+mn-ea") if east else latin
    if requested and requested.startswith("+"):
        fonts = theme.get("majorFont" if requested.startswith("+mj") else "minorFont", {})
        if east:
            return (fonts.get("ea") or fonts.get("supplemental", {}).get("Hans")
                    or fonts.get("supplemental", {}).get("Hant"))
        return fonts.get("latin")
    return requested


def text_height(lines, width, font_size, family, spacing_hint=None):
    matched = font_file(family) if family else None
    measured = ImageFont.truetype(matched[0], max(1, round(font_size * 3))) if matched else None

    def text_width(text):
        if measured is not None:
            return measured.getlength(text) / 3
        return font_size * sum(1 if unicodedata.east_asian_width(c) in {"W", "F"} else 0.57 for c in text)

    total = 0
    for paragraph in lines:
        words = re.findall(r"[\u2e80-\uffff]|[^\s\u2e80-\uffff]+|\s+", paragraph)
        row, rows = "", 1
        for word in words:
            if text_width(row + word) > width and row.strip():
                row, rows = "", rows + 1
            word = word.lstrip() if not row else word
            if text_width(word) > width:
                return float("inf")
            row += word
        total += rows
    line_spacing = spacing_hint or font_size * 1.26
    return total * line_spacing + max(len(lines) - 1, 0) * font_size * 0.2


def fit_text(lines, box, style, theme, title, caption=False):
    if not lines:
        return 0, True, None
    name = font_name(style, theme, " ".join(lines), title)
    left, top, right, bottom = style.get("margins_pt", (6, 3, 6, 3))
    min_size = 10 if caption else (19 if title else 15)
    nominal = max(min_size, min(66 if title else 32, round(style["nominal_size_pt"])))
    for size in range(nominal, min_size - 1, -1):
        paragraph_width = max(1, box.w - left - right - (8 if len(lines) > 1 else 0))
        if text_height(lines, paragraph_width, size, name) <= box.h - top - bottom:
            return size, size == style["nominal_size_pt"], name
    return None, False, name


def props_for_fallback(size):
    return {"nominal_size_pt": size, "margins_pt": (4, 2, 4, 2)}


def layout_slots(layout, canvas):
    results = {"title": [], "text": [], "visual": []}
    occupied = []
    for item in layout.placeholders:
        kind = placeholder_type(item)
        box = shape_box(item)
        if not box.inside(canvas):
            continue
        idx = item.placeholder_format.idx
        slot = (idx, box, {**resolved_properties(layout, item), "type": kind})
        if kind in HEADS:
            results["title"].append(slot)
        if kind in TEXT:
            results["text"].append(slot)
        if kind in PICTURE or kind in {"CHART", "TABLE"}:
            results["visual"].append(slot)
        if kind in FOOT:
            occupied.append(box)
    for shape_set in (layout.shapes, layout.slide_master.shapes):
        for shape in shape_set:
            if shape.is_placeholder:
                continue
            box = shape_box(shape)
            # Full-plane background art and broad background strips may intentionally underlay content.
            if (box.inside(canvas) and box.area < canvas.area * 0.27
                    and (box.w < canvas.w * 0.78 or box.h < canvas.h * 0.08)):
                occupied.append(box)
    return results, occupied


def carving(box, avoid, gap=7):
    """Find maximal free subrectangles against inherited objects and selected slots."""
    regions = [box]
    for obstruction in avoid:
        next_regions = []
        for region in regions:
            if not region.intersects(obstruction, gap=gap):
                next_regions.append(region)
                continue
            left = obstruction.x - gap - region.x
            right_start = obstruction.right + gap
            above = obstruction.y - gap - region.y
            below_start = obstruction.bottom + gap
            next_regions.extend((Box(region.x, region.y, left, region.h),
                                 Box(right_start, region.y, region.right - right_start, region.h),
                                 Box(region.x, region.y, region.w, above),
                                 Box(region.x, below_start, region.w, region.bottom - below_start)))
        regions = sorted({x for x in next_regions if x.w >= 55 and x.h >= 22},
                         key=lambda x: (-x.area, x.x, x.y, x.w, x.h))[:36]
    return regions


def visual_slots(native, free, required, items, selected):
    count = len(items)
    if count == 0:
        return []
    picked = [None] * count
    used = list(selected)
    accepted = {"image": {"PICTURE", "BITMAP"}, "chart": {"CHART"}, "table": {"TABLE"}}
    for i, visual in enumerate(items):
        kind = visual["type"]
        compatible = accepted[kind] | {"OBJECT", "VERTICAL_OBJECT"}
        candidates = [slot for slot in native if slot[2].get("type") in compatible
                      and slot[1].w >= required[0] and slot[1].h >= required[1]
                      and not any(slot[1].intersects(b, 1) for b in used)]
        key = lambda slot: (slot[2]["type"] in accepted[kind], slot[1].area, -slot[1].y, -slot[1].x)
        if candidates:
            picked[i] = max(candidates, key=key)
            used.append(picked[i][1])
    remaining = picked.count(None)
    if not remaining:
        return picked
    candidates = []
    for region in carving(free, used):
        for across in range(1, remaining + 1):
            rows = (remaining + across - 1) // across
            width = (region.w - 10 * (across - 1)) / across
            height = (region.h - 10 * (rows - 1)) / rows
            if width >= required[0] and height >= required[1]:
                slots = [(None, Box(region.x + (i % across) * (width + 10),
                                    region.y + (i // across) * (height + 10), width, height), {})
                         for i in range(remaining)]
                candidates.append((width * height * min(width / height, height / width), slots))
    if not candidates:
        return None
    fallback = iter(max(candidates, key=lambda item: item[0])[1])
    return [slot if slot is not None else next(fallback) for slot in picked]


def plan_on_layout(key, layout, theme, slide, canvas):
    slots, avoid = layout_slots(layout, canvas)
    role = slide["role"]
    title = [slide["title"]]
    body = slide.get("body", [])
    visuals = slide.get("visuals", [])
    cover = role == "cover"
    margin = canvas.w * 0.052
    content = Box(margin, canvas.h * 0.045, canvas.w - margin * 2, canvas.h * 0.88)
    title_defaults = (None, Box(content.x, content.y + (canvas.h * 0.12 if cover else 0),
                                content.w, canvas.h * (0.29 if cover else 0.16)), props_for_fallback(30))
    title_candidates = (slots["title"] + [title_defaults])
    winner = None
    for title_idx, title_box, title_style in title_candidates:
        if title_idx is None and any(title_box.intersects(box, -2) for box in avoid):
            continue
        title_size, title_keep, title_font = fit_text(title, title_box, title_style, theme, True)
        if title_size is None:
            continue
        used = [title_box, *avoid]
        bodies = [(None, None, None, (None, False, None))] if not body else []
        for body_idx, body_box, body_style in slots["text"]:
            if body and not any(body_box.intersects(b, -4) for b in used):
                fit = fit_text(body, body_box, body_style, theme, False)
                if fit[0] is not None:
                    bodies.append((body_idx, body_box, body_style, fit))
        regions = carving(content, used)
        for region in regions[:8] if body else []:
            fractions = (0.38, 0.47, 1) if visuals else (1,)
            for fraction in fractions:
                # Try stacked and side-by-side positions and rank all feasible assignments.
                for body_box in {Box(region.x, region.y, region.w * fraction, region.h),
                                 Box(region.x, region.y, region.w, region.h * fraction)}:
                    body_style = props_for_fallback(max(17, min(24, round(canvas.h * 0.05))))
                    fit = fit_text(body, body_box, body_style, theme, False)
                    if fit[0] is not None:
                        bodies.append((None, body_box, body_style, fit))
        for body_idx, body_box, body_style, body_fit in bodies:
            boxes = [*used, body_box] if body_box is not None else used
            visual = visual_slots(slots["visual"], content, (canvas.w * 0.156, canvas.h * 0.18), visuals, boxes)
            if visual is None:
                continue
            name = layout.name.casefold()
            role_bonus = (15 if cover and any(k in name for k in ("cover", "title slide", "封面")) else 0)
            if cover and any(placeholder_type(s) == "CENTER_TITLE" for s in layout.placeholders):
                role_bonus += 12
            if not cover and any(placeholder_type(s) == "CENTER_TITLE" for s in layout.placeholders):
                role_bonus -= 16
            if not cover and title_box.y > canvas.h * 0.27:
                role_bonus -= 25
            score = (25 * (title_idx is not None) + 24 * (body_idx is not None)
                     + sum(20 * (idx is not None) + 35 * b.area / canvas.area for idx, b, _ in visual)
                     + min(29, title_size) * 0.24 + min(25, body_fit[0] or 0) * 0.33 + role_bonus)
            if slide.get("layout") in {key, layout.name}:
                score += 1000
            candidate = (score, key, layout, theme, (title_idx, title_box, title_style,
                         (title_size, title_keep, title_font)), (body_idx, body_box, body_style, body_fit), visual)
            if winner is None or score > winner[0]:
                winner = candidate
    return winner


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing nonempty {label}")


def verify_plan(plan, base):
    slides = plan.get("slides", [])
    if not slides:
        raise ValueError("Plan must include slides")
    if plan.get("required_slides") is not None and len(slides) != int(plan["required_slides"]):
        raise ValueError(f"Slide count {len(slides)} differs from requested {plan['required_slides']}")
    evidence = plan.get("evidence", {})
    for token, item in evidence.items():
        required_text(item.get("source"), f"evidence {token} source")
        required_text(item.get("locator"), f"evidence {token} locator")
    for i, slide in enumerate(slides, 1):
        required_text(slide.get("title"), f"slide {i} title")
        required_text(slide.get("role"), f"slide {i} narrative role")
        required_text(slide.get("notes"), f"slide {i} notes")
        if not slide.get("evidence") and slide["role"] not in {"cover", "transition", "backup"}:
            raise ValueError(f"Slide {i} does not identify supporting source evidence")
        for visual in slide.get("visuals", []):
            if visual.get("type") not in VISUALS:
                raise ValueError(f"Slide {i} has unsupported visual type: {visual.get('type')}")
            required_text(visual.get("evidence"), f"slide {i} visual evidence")
            if visual["type"] == "image":
                local_asset(base, visual["path"])
        referenced = slide.get("evidence", []) + [v["evidence"] for v in slide.get("visuals", [])]
        missing = sorted(set(referenced) - evidence.keys())
        if missing:
            raise ValueError(f"Slide {i} refers to undefined evidence ids {missing}")
    if not plan.get("qa", []) and plan.get("purpose") == "report":
        raise ValueError("Report plan needs a source-bound Q&A section")
    for row in plan.get("qa", []):
        required_text(row.get("question"), "Q&A question")
        required_text(row.get("answer"), "Q&A answer")
        if any(i < 1 or i > len(slides) for i in row.get("pages", [])):
            raise ValueError("Q&A points to a nonexistent slide")
        if (not row.get("evidence") or set(row["evidence"]) - evidence.keys()):
            raise ValueError("Q&A needs a valid evidence id")
    return slides


def timings(plan, slides):
    total = plan.get("duration_seconds")
    if total is None:
        return [None for _ in slides]
    q_and_a = int(plan.get("qa_seconds", 0))
    available = int(total) - q_and_a
    if available < 0 or q_and_a < 0:
        raise ValueError("Invalid total or Q&A duration")
    stated = [slide.get("seconds") for slide in slides]
    if all(s is not None for s in stated):
        if any(s < 0 for s in stated) or sum(stated) != available:
            raise ValueError("Sum of slide timings and Q&A must equal the given duration")
        return stated
    if any(s is not None for s in stated):
        raise ValueError("Provide seconds on every slide or let the script allocate the full budget")
    weights = [WEIGHT.get(slide["role"], 1.0) for slide in slides]
    if plan.get("audience_type") == "expert":
        weights = [weight * (1.18 if slide["role"] in {"method", "result"} else 0.84)
                   for weight, slide in zip(weights, slides)]
    if plan.get("audience_type") == "general":
        weights = [weight * (1.26 if slide["role"] == "problem" else 0.96)
                   for weight, slide in zip(weights, slides)]
    if not sum(weights):
        raise ValueError("A timed deck needs main slides apart from backup slides")
    exact = [available * weight / sum(weights) for weight in weights]
    seconds = [int(x) for x in exact]
    order = sorted(range(len(weights)), key=lambda i: exact[i] - seconds[i], reverse=True)
    for i in order[:available - sum(seconds)]:
        seconds[i] += 1
    return seconds


def write_frame(frame, lines, size, keep, *, fallback=False):
    frame.clear()
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    if fallback:
        frame.margin_left = frame.margin_right = Pt(4)
        frame.margin_top = frame.margin_bottom = Pt(2)
    for i, line in enumerate(lines):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = line
        if not keep:
            p.font.size = Pt(size)
        if fallback:
            p.space_after = Pt(3 if len(lines) > 1 else 0)


def add_text(slide, assignment, lines, role):
    idx, box, _, (size, keep, family) = assignment
    if not lines:
        return None
    ph = next((p for p in slide.placeholders if p.placeholder_format.idx == idx and p.has_text_frame), None)
    shape = ph if ph is not None else slide.shapes.add_textbox(*box.pptx_args())
    if ph is None:
        shape.name = "Research " + role
    write_frame(shape.text_frame, lines, size, keep and ph is not None, fallback=ph is None)
    matched = font_file(family) if family else None
    return {"role": role, "shape_id": shape.shape_id, "placeholder": idx if ph is not None else None,
            "box_pt": box.to_list(), "size_pt": size, "requested_font": family,
            "font_family_available": matched[1] if matched is not None else None}


def add_visual(slide, assignment, visual, base, theme, placeholder_specs):
    idx, box, _ = assignment
    caption = visual.get("caption", "")
    caption_box = None
    if caption:
        caption_style = props_for_fallback(11)
        for height in (24, 34, 44):
            caption_box = Box(box.x, box.bottom - height, box.w, height)
            cap_size, _, _ = fit_text([caption], caption_box, caption_style, theme, False, caption=True)
            if cap_size:
                break
        else:
            raise ValueError("Evidence caption cannot fit in the selected slot")
        box = Box(box.x, box.y, box.w, box.h - caption_box.h - 3)
        if box.h < 28:
            raise ValueError("Evidence panel is too short after caption placement")
    result = {"placeholder_box": idx, "type": visual["type"], "evidence": visual["evidence"],
              "box_pt": box.to_list(), "caption": caption}
    if visual["type"] == "image":
        image = local_asset(base, visual["path"])
        with Image.open(image) as source:
            width, height = source.size
        scale = min(box.w / width, box.h / height)
        width_pt, height_pt = width * scale, height * scale
        shape = slide.shapes.add_picture(str(image), Pt(box.x + (box.w - width_pt) / 2),
                                           Pt(box.y + (box.h - height_pt) / 2), Pt(width_pt), Pt(height_pt))
        description = shape._element.xpath(".//p:cNvPr")[0]
        description.set("descr", caption or str(visual["evidence"]))
        result.update({"sha256": digest(image), "resolution_px": [width, height],
                       "effective_ppi": round(72 / scale), "placed_box_pt": shape_box(shape).to_list()})
    elif visual["type"] == "table":
        rows = [[str(value) for value in row] for row in visual["rows"]]
        if not rows or not rows[0] or any(len(row) != len(rows[0]) for row in rows):
            raise ValueError("Editable table requires rectangular nonempty rows")
        row_height = min(box.h / len(rows), 36)
        if row_height < 15:
            raise ValueError("Too many table rows for the selected layout")
        table_box = Box(box.x, box.y, box.w, row_height * len(rows))
        shape = slide.shapes.add_table(len(rows), len(rows[0]), *table_box.pptx_args())
        table = shape.table
        for i, row in enumerate(rows):
            table.rows[i].height = Pt(row_height)
            for j, text in enumerate(row):
                cell = table.cell(i, j)
                size, _, _ = fit_text([text], Box(0, 0, box.w / len(row), row_height),
                                      props_for_fallback(12), theme, False, caption=True)
                if not size:
                    raise ValueError(f"Table cell {i + 1},{j + 1} overflows selected layout")
                write_frame(cell.text_frame, [text], size, False, fallback=True)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        result.update({"rows": len(rows), "columns": len(rows[0])})
    else:
        kinds = {"line": XL_CHART_TYPE.LINE_MARKERS, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                 "column": XL_CHART_TYPE.COLUMN_CLUSTERED, "scatter": XL_CHART_TYPE.XY_SCATTER}
        kind = visual.get("chart_type", "column")
        if kind not in kinds or not visual.get("series"):
            raise ValueError(f"Unsupported or empty chart {kind}")
        if kind == "scatter":
            data = XyChartData()
            for series in visual["series"]:
                item = data.add_series(series["name"])
                for x, y in series["points"]:
                    item.add_data_point(x, y)
        else:
            data = CategoryChartData()
            data.categories = visual["categories"]
            for series in visual["series"]:
                if len(series["values"]) != len(visual["categories"]):
                    raise ValueError("Each data series must align with every category")
                data.add_series(series["name"], series["values"])
        shape = slide.shapes.add_chart(kinds[kind], *box.pptx_args(), data)
        shape.chart.has_legend = len(visual["series"]) > 1
        shape.chart.has_title = bool(visual.get("title"))
        if visual.get("title"):
            shape.chart.chart_title.text_frame.text = visual["title"]
        if kind in {"bar", "column"} and visual.get("value_min") is None and visual.get("value_max") is None:
            values = [value for series in visual["series"] for value in series["values"] if value is not None]
            if values and min(values) >= 0:
                shape.chart.value_axis.minimum_scale = 0
            elif values and max(values) <= 0:
                shape.chart.value_axis.maximum_scale = 0
        if visual.get("value_min") is not None:
            shape.chart.value_axis.minimum_scale = visual["value_min"]
        if visual.get("value_max") is not None:
            shape.chart.value_axis.maximum_scale = visual["value_max"]
        for axis_name, key in (("category_axis", "x_title"), ("value_axis", "y_title")):
            if visual.get(key):
                axis = getattr(shape.chart, axis_name)
                axis.has_title = True
                axis.axis_title.text_frame.text = visual[key]
    shape.name = "Evidence " + str(visual["evidence"])
    bound_to_slot = False
    if idx in placeholder_specs:
        native_property = shape._element.xpath("./*/p:nvPr")
        if native_property:
            native_property[0].insert(0, deepcopy(placeholder_specs[idx]))
            bound_to_slot = True
    result["shape_id"] = shape.shape_id
    result["native_placeholder_link"] = bound_to_slot
    if caption_box is not None:
        if visual["type"] in {"table", "image"}:
            caption_box = Box(caption_box.x, min(caption_box.y, shape_box(shape).bottom + 4),
                              caption_box.w, caption_box.h)
        cap = slide.shapes.add_textbox(*caption_box.pptx_args())
        cap.name = "Evidence caption " + str(visual["evidence"])
        write_frame(cap.text_frame, [caption], cap_size, False, fallback=True)
    return result


def trim_example_pages(prs):
    for record in list(prs.slides._sldIdLst):
        prs.part.drop_rel(record.rId)
        prs.slides._sldIdLst.remove(record)


def collect_footer_examples(prs):
    rules = {}
    for slide in prs.slides:
        part_name = str(slide.slide_layout.part.partname)
        if part_name not in rules:
            shapes = [deepcopy(shape._element) for shape in slide.placeholders
                      if placeholder_type(shape) in FOOT and shape.has_text_frame and shape.text.strip()
                      and not shape._element.xpath(".//a:hlinkClick")]
            rules[part_name] = (shapes, slide._element.get("showMasterSp"))
    return rules


def apply_footer_examples(slide, rule, page_number):
    if not rule:
        return []
    elements, show_master = rule
    if show_master is not None:
        slide._element.set("showMasterSp", show_master)
    copied = []
    for element in elements:
        clone = deepcopy(element)
        nv = clone.xpath(".//p:cNvPr")[0]
        nv.set("id", str(max((shape.shape_id for shape in slide.shapes), default=1) + 1))
        for field in clone.xpath(".//a:fld"):
            if field.get("type") == "slidenum":
                for text in field.xpath("./a:t"):
                    text.text = str(page_number)
        slide.shapes._spTree.insert_element_before(clone, "p:extLst")
        copied.append(nv.get("name"))
    return copied


def notes_for(slide_spec, evidence, seconds):
    blocks = [slide_spec["notes"]]
    if slide_spec.get("transition"):
        blocks.append("Transition: " + slide_spec["transition"])
    if seconds is not None:
        blocks.append(f"Time: {seconds} s")
    ids = dict.fromkeys(slide_spec.get("evidence", []) + [v["evidence"] for v in slide_spec.get("visuals", [])])
    for token in ids:
        row = evidence[token]
        blocks.append(f"[{token}] {row['source']} / {row['locator']}")
    return "\n".join(blocks)


def build(plan_path, destination, template):
    plan = read_json(plan_path)
    base = Path(plan_path).resolve().parent
    specs = verify_plan(plan, base)
    times = timings(plan, specs)
    prs = load_presentation(template)
    footer_examples = collect_footer_examples(prs)
    trim_example_pages(prs)
    canvas = canvas_for(prs)
    template_info = inspect_presentation(prs)
    layout_set = list(all_layouts(prs))
    pages, failures = [], []
    for i, (spec, seconds) in enumerate(zip(specs, times), 1):
        fits = [fit for key, layout, theme in layout_set
                if (fit := plan_on_layout(key, layout, theme, spec, canvas)) is not None]
        if not fits:
            failures.append({"slide": i, "reason": "No layout fits. Condense a supported claim, change its layout, or move optional detail to notes."})
            continue
        _, key, layout, theme, title, body, visuals = max(fits, key=lambda fit: fit[0])
        slide = prs.slides.add_slide(layout)
        assigned = [add_text(slide, title, [spec["title"]], "title"), add_text(slide, body, spec.get("body", []), "body")]
        occupied = {item["placeholder"] for item in assigned if item is not None and item["placeholder"] is not None}
        placeholder_specs = {}
        for ph in list(slide.placeholders):
            idx = ph.placeholder_format.idx
            if idx not in occupied and placeholder_type(ph) not in FOOT:
                descriptor = ph._element.xpath(".//p:ph")
                if descriptor:
                    placeholder_specs[idx] = deepcopy(descriptor[0])
                ph._element.getparent().remove(ph._element)
        try:
            images = [add_visual(slide, assignment, visual, base, theme, placeholder_specs)
                      for assignment, visual in zip(visuals, spec.get("visuals", []))]
        except ValueError as error:
            record = prs.slides._sldIdLst[-1]
            prs.part.drop_rel(record.rId)
            prs.slides._sldIdLst.remove(record)
            failures.append({"slide": i, "reason": str(error)})
            continue
        if slide.notes_slide.notes_text_frame is not None:
            slide.notes_slide.notes_text_frame.text = notes_for(spec, plan["evidence"], seconds)
        footers = apply_footer_examples(slide, footer_examples.get(str(layout.part.partname)), len(pages) + 1)
        pages.append({"requested_page": i, "page": len(pages) + 1, "role": spec["role"], "title": spec["title"],
                      "evidence": spec.get("evidence", []), "seconds": seconds, "layout_id": key, "layout": layout.name,
                      "layout_part": str(layout.part.partname), "master_part": str(layout.slide_master.part.partname),
                      "sample_footer_placeholders": footers,
                      "fonts_and_text_slots": [item for item in assigned if item], "visuals": images,
                      "starting_page": spec.get("starting_page"), "changes": spec.get("changes", []),
                      "uncertainty": spec.get("uncertainty", []),
                      "requested_layout_fallback": bool(spec.get("layout") and spec["layout"] not in {key, layout.name})})
    target = Path(destination).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if template and Path(template).resolve() == target:
        raise ValueError("Choose a new destination for the generated presentation")
    report = {"template": str(template) if template else None, "template_sha256": digest(template),
              "deck": target.name if pages else None, "deck_sha256": None,
              "audience": plan.get("audience"), "objective": plan.get("objective"),
              "duration_seconds": plan.get("duration_seconds"), "qa_seconds": plan.get("qa_seconds"),
              "status": "partial" if failures else "ready_for_render", "qa": plan.get("qa", []),
              "template_inventory": template_info, "pages": pages, "evidence": plan.get("evidence", {}),
              "failed_slides": failures}
    if pages:
        temporary = target.with_name(target.name + ".tmp")
        prs.save(str(temporary))
        temporary.replace(target)
        report["deck_sha256"] = digest(target)
        report["verified_layouts"] = [str(slide.slide_layout.part.partname)
                                      for slide in load_presentation(target).slides]
    write_json(target.with_suffix(".report.json"), report)
    return report


def extract_deck(input_file, directory):
    """Extract live objects for reflow into a different template; keep unsupported objects visible in the audit."""
    prs = load_presentation(input_file)
    root = Path(directory).resolve()
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    slides = []
    evidence = {}
    for i, source in enumerate(prs.slides, 1):
        title_shape = source.shapes.title
        title = title_shape.text if title_shape is not None and title_shape.text.strip() else ""
        body, visuals, review = [], [], []
        slide_token = f"starting-slide-{i}"
        evidence[slide_token] = {"source": Path(input_file).name, "locator": f"slide {i}"}
        for shape in source.shapes:
            if shape.is_placeholder and placeholder_type(shape) in FOOT:
                continue
            token = f"s{i}-object-{shape.shape_id}"
            if shape.has_table:
                rows = [[cell.text for cell in row.cells] for row in shape.table.rows]
                evidence[token] = {"source": Path(input_file).name, "locator": f"slide {i}, object {shape.shape_id}"}
                visuals.append({"type": "table", "rows": rows, "evidence": token})
            elif shape.has_chart:
                chart = shape.chart
                kind = {XL_CHART_TYPE.COLUMN_CLUSTERED: "column", XL_CHART_TYPE.BAR_CLUSTERED: "bar",
                        XL_CHART_TYPE.LINE_MARKERS: "line", XL_CHART_TYPE.LINE: "line"}.get(chart.chart_type)
                if kind and len(chart.plots) == 1:
                    evidence[token] = {"source": Path(input_file).name, "locator": f"slide {i}, object {shape.shape_id}"}
                    visuals.append({"type": "chart", "chart_type": kind, "evidence": token,
                                    "categories": [category.label for category in chart.plots[0].categories],
                                    "series": [{"name": s.name, "values": list(s.values)} for s in chart.series]})
                else:
                    review.append(f"Chart {shape.shape_id} requires review of its source data and formatting")
            elif shape._element.tag == qn("p:pic"):
                image = shape.image
                path = assets / f"s{i}-object-{shape.shape_id}.{image.ext}"
                path.write_bytes(image.blob)
                crop = [shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom]
                if any(abs(v) > 0.001 for v in crop):
                    review.append(f"Image {shape.shape_id} was cropped in the starting deck. Compare the original viewport before reuse.")
                try:
                    with Image.open(path) as check:
                        check.verify()
                except (OSError, ValueError):
                    review.append(f"Image {shape.shape_id} requires a validated image conversion: {path.name}")
                    continue
                evidence[token] = {"source": Path(input_file).name, "locator": f"slide {i}, object {shape.shape_id}"}
                visuals.append({"type": "image", "path": path.relative_to(root).as_posix(), "evidence": token})
            elif shape.has_text_frame and (title_shape is None or shape.shape_id != title_shape.shape_id):
                body.extend(p.text for p in shape.text_frame.paragraphs if p.text.strip())
            elif not shape.is_placeholder:
                review.append(f"Inspect source object {shape.shape_id} ({shape.name}); no automatic semantic conversion")
        notes = source.notes_slide.notes_text_frame if source.has_notes_slide else None
        slides.append({"starting_page": i, "role": "cover" if i == 1 else "content", "title": title, "body": body,
                       "notes": notes.text if notes is not None else "", "evidence": [slide_token],
                       "visuals": visuals, "uncertainty": review})
    extracted = {"starting_deck_sha256": digest(input_file), "starting_deck": Path(input_file).name,
                 "slides": slides, "evidence": evidence}
    write_json(root / "starting-deck.plan.json", extracted)
    return extracted


def replace_paragraph_text(paragraph, old, new):
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    nodes = paragraph.xpath("./a:r/a:t|./a:fld/a:t", namespaces=ns)
    original = "".join(node.text or "" for node in nodes)
    starts = [match.start() for match in re.finditer(re.escape(old), original)]
    if len(starts) != 1:
        return len(starts)
    begin = starts[0]
    end = begin + len(old)
    position = 0
    inserted = False
    for node in nodes:
        line = node.text or ""
        node_end = position + len(line)
        if node_end > begin and position < end:
            if node.getparent().tag == qn("a:fld"):
                raise ValueError("Patch targets a generated field. Edit its owning property instead.")
            left = line[:max(0, begin - position)]
            right = line[max(0, end - position):]
            node.text = left + (new if not inserted else "") + right
            inserted = True
        position = node_end
    return 1


def patch_deck(input_file, edits_file, destination):
    """Patch exact text occurrences in the selected slides; copy all other parts byte-for-byte."""
    edits = read_json(edits_file)
    if not edits or not isinstance(edits, list):
        raise ValueError("Patch requires a nonempty JSON list of edits")
    original = Path(input_file).resolve()
    output = Path(destination).resolve()
    if original == output:
        raise ValueError("Patch needs a distinct output file")
    prs = load_presentation(original)
    p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    a = "http://schemas.openxmlformats.org/drawingml/2006/main"
    groups = {}
    change_log = []
    clean_parser = etree.XMLParser(resolve_entities=False, no_network=True)
    with zipfile.ZipFile(original) as source:
        for edit in edits:
            number = int(edit["page"])
            if not 1 <= number <= len(prs.slides):
                raise ValueError(f"Patch slide {number} does not exist")
            slide = prs.slides[number - 1]
            role = edit.get("target", "slide")
            if role == "notes":
                if not slide.has_notes_slide:
                    raise ValueError(f"Slide {number} has no native notes to edit")
                name = str(slide.notes_slide.part.partname).lstrip("/")
            elif role == "slide":
                name = str(slide.part.partname).lstrip("/")
            else:
                raise ValueError(f"Unsupported patch target {role}")
            if name not in groups:
                groups[name] = etree.fromstring(source.read(name), parser=clean_parser)
            root = groups[name]
            old = edit["before"]
            new = edit["after"]
            required_text(old, "patch before text")
            candidates = root.xpath(".//p:sp", namespaces={"p": p})
            if edit.get("shape_id") is not None:
                candidates = [shape for shape in candidates
                              if shape.find(f"./{{{p}}}nvSpPr/{{{p}}}cNvPr").get("id") == str(edit["shape_id"])]
            paragraphs = [para for shape in candidates for para in shape.xpath("./p:txBody/a:p", namespaces={"p": p, "a": a})]
            matches = sum(replace_paragraph_text(para, old, new) for para in paragraphs)
            if matches != 1:
                raise ValueError(f"Patch slide {number} matches {matches} occurrences of {old!r}; provide a unique shape_id and before string")
            change_log.append({"page": number, "target": role, "part": name, "before": old, "after": new,
                               "shape_id": edit.get("shape_id"), "evidence": edit.get("evidence"),
                               "reason": edit.get("reason")})
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_name(output.name + ".tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as target:
            for member in source.infolist():
                name = member.filename
                if name in groups:
                    data = etree.tostring(groups[name], xml_declaration=True, encoding="UTF-8", standalone=True)
                else:
                    data = source.read(name)
                target.writestr(member, data)
    temporary.replace(output)
    with zipfile.ZipFile(original) as before, zipfile.ZipFile(output) as after:
        identical = {name for name in before.namelist() if before.read(name) == after.read(name)}
        unlisted = sorted(set(before.namelist()) - identical - groups.keys())
    report = {"status": "ready_for_render" if not unlisted else "partial", "changes": change_log,
              "before_sha256": digest(original), "after_sha256": digest(output),
              "verified_untouched_parts": len(identical), "unexpectedly_modified_parts": unlisted}
    write_json(output.with_suffix(".report.json"), report)
    return report


def compile_pdf(input_file, target):
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office is None:
        if os.name == "nt" and shutil.which("powershell.exe"):
            environment = dict(os.environ)
            environment["RESEARCH_DECK_INPUT"] = str(Path(input_file).resolve())
            environment["RESEARCH_DECK_PDF"] = str(Path(target).resolve())
            script = """
                $ErrorActionPreference = 'Stop'
                $alreadyRunning = [bool](Get-Process POWERPNT -ErrorAction SilentlyContinue)
                $app = New-Object -ComObject PowerPoint.Application
                $presentation = $null
                try {
                    $presentation = $app.Presentations.Open($env:RESEARCH_DECK_INPUT, -1, 0, 0)
                    $presentation.SaveAs($env:RESEARCH_DECK_PDF, 32)
                } finally {
                    if ($presentation) { $presentation.Close() }
                    if (-not $alreadyRunning) { $app.Quit() }
                }
            """
            result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                    env=environment, timeout=110, capture_output=True, text=True, check=False)
            if result.returncode == 0 and Path(target).is_file():
                return
            raise ValueError(f"PowerPoint PDF export failed: {result.stderr.strip()}")
        raise ValueError("LibreOffice executable (soffice) is unavailable. Use a real PowerPoint exporter if present, then audit the actual PDF.")
    with TemporaryDirectory(prefix="research-deck-") as folder:
        folder = Path(folder).resolve()
        profile = (folder / "profile").as_uri()
        process = subprocess.run([office, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf",
                                  "--outdir", str(folder), str(Path(input_file).resolve())],
                                 timeout=145, capture_output=True, text=True, check=False)
        expected = folder / (Path(input_file).stem + ".pdf")
        if process.returncode != 0 or not expected.is_file():
            raise ValueError(f"Real LibreOffice render failed ({process.returncode}): {process.stderr.strip()} {process.stdout.strip()}")
        shutil.copyfile(expected, target)


def straight_text(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return "".join(c for c in normalized if c.isalnum())


def audit_pdf(deck, pdf, directory):
    import pymupdf as fitz

    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    prs = load_presentation(deck)
    canvas = canvas_for(prs)
    warnings = []
    records = []
    with fitz.open(pdf) as doc:
        if len(doc) != len(prs.slides):
            warnings.append(f"PDF has {len(doc)} pages but PowerPoint contains {len(prs.slides)} slides")
        for i, page in enumerate(doc, 1):
            output = directory / f"slide-{i:02d}.png"
            page.get_pixmap(matrix=fitz.Matrix(1.6, 1.6), alpha=False).save(output)
            text = straight_text(page.get_text())
            missing, outliers = [], []
            if i <= len(prs.slides):
                for shape in prs.slides[i - 1].shapes:
                    if shape.is_placeholder and placeholder_type(shape) in FOOT:
                        continue
                    box = shape_box(shape)
                    if not box.inside(canvas):
                        outliers.append(shape.name)
                    if shape.has_text_frame:
                        for paragraph in shape.text_frame.paragraphs:
                            token = straight_text(paragraph.text)
                            if len(token) > 4 and token not in text:
                                missing.append({"shape": shape.name, "text": paragraph.text})
            if missing:
                warnings.append(f"Page {i} has text absent or split in PDF extraction; inspect rendered page")
            if outliers:
                warnings.append(f"Page {i} has geometry outside logical slide bounds")
            records.append({"page": i, "png": output.name, "fonts_in_pdf": sorted({font[3] for font in page.get_fonts()}),
                            "unconfirmed_text": missing, "off_canvas": outliers})
    report = {"deck_sha256": digest(deck), "pdf_sha256": digest(pdf), "pages": records, "review_flags": warnings,
              "status": "review_required" if warnings else "automated_checks_passed"}
    write_json(directory / "preview.audit.json", report)
    return report


def paper_index(source, destination):
    import pymupdf as fitz

    index = []
    caption = re.compile(r"^\s*(Figure|Fig\.?|Table|图|表)\s*([SＡ-ＺA-Z]?\d+(?:\.\d+)?)\b", re.I)
    with fitz.open(source) as doc:
        if doc.needs_pass:
            raise ValueError("The paper PDF is encrypted; record the material limitation")
        for page_index, page in enumerate(doc, 1):
            text = page.get_text(sort=True)
            hits = []
            for block in page.get_text("blocks", sort=True):
                if block[6] != 0:
                    continue
                quote = block[4].strip()
                candidate = caption.match(quote)
                if candidate:
                    hits.append({"label_as_printed": candidate.group(0).strip(), "text": quote,
                                 "box_pt": list(block[:4])})
            index.append({"pdf_page": page_index, "width_pt": page.rect.width, "height_pt": page.rect.height,
                          "caption_candidates": hits, "text": text, "needs_visual_ocr": len(text.strip()) < 40})
    record = {"source": Path(source).name, "sha256": digest(source), "pages": index}
    write_json(destination, record)
    return record


def crop_pdf(source, page_number, box, output, dpi):
    import pymupdf as fitz

    with fitz.open(source) as doc:
        if not 1 <= page_number <= len(doc):
            raise ValueError("PDF page number is outside the source document")
        page = doc[page_number - 1]
        clip = fitz.Rect(*box)
        if not page.rect.contains(clip) or clip.is_empty:
            raise ValueError("Crop box must be nonempty and entirely within the source page")
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        page.get_pixmap(clip=clip, matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False).save(output)
        return {"source": Path(source).name, "sha256": digest(source), "pdf_page": page_number,
                "crop_box_pt": box, "image_path": str(output), "dpi": dpi}


def render_deck(deck, directory):
    folder = Path(directory).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / (Path(deck).stem + ".pdf")
    compile_pdf(deck, pdf)
    audit = audit_pdf(deck, pdf, folder)
    return {"pdf": str(pdf), "audit": str(folder / "preview.audit.json"),
            "pages": len(audit["pages"]), "status": audit["status"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect = commands.add_parser("inspect", help="inventory actual master/layout/placeholder rules")
    inspect.add_argument("input")
    inspect.add_argument("output")
    recover = commands.add_parser("extract", help="extract native source content for target-template reflow")
    recover.add_argument("input")
    recover.add_argument("directory")
    create = commands.add_parser("build", help="fill native layouts from an evidence-linked plan")
    create.add_argument("plan")
    create.add_argument("output")
    create.add_argument("--template")
    create.add_argument("--preview-dir", help="render and audit real PDF/PNG just after building")
    patch = commands.add_parser("patch", help="perform narrowly scoped edit on verifiable text spans")
    patch.add_argument("input")
    patch.add_argument("edits")
    patch.add_argument("output")
    render = commands.add_parser("render", help="render a real .pptx with LibreOffice, then audit the PDF")
    render.add_argument("deck")
    render.add_argument("directory")
    audit = commands.add_parser("audit", help="audit a real PDF exported from the deck and create PNGs")
    audit.add_argument("deck")
    audit.add_argument("pdf")
    audit.add_argument("directory")
    paper = commands.add_parser("paper-index", help="collect PDF text and caption locations for manual evidence checks")
    paper.add_argument("input")
    paper.add_argument("output")
    crop = commands.add_parser("crop", help="save a verified page rectangle as an unaltered figure source")
    crop.add_argument("input")
    crop.add_argument("page", type=int)
    crop.add_argument("output")
    crop.add_argument("box", type=float, nargs=4)
    crop.add_argument("--dpi", type=int, default=220)
    args = parser.parse_args(argv)
    if args.command == "inspect":
        write_json(args.output, inspect_presentation(load_presentation(args.input)))
    elif args.command == "extract":
        extract_deck(args.input, args.directory)
    elif args.command == "build":
        report = build(args.plan, args.output, args.template)
        if report["status"] == "partial":
            print(json.dumps(report["failed_slides"], ensure_ascii=False), file=sys.stderr)
            return 2
        if args.preview_dir:
            print(json.dumps(render_deck(args.output, args.preview_dir), ensure_ascii=False))
    elif args.command == "patch":
        patch_deck(args.input, args.edits, args.output)
    elif args.command == "paper-index":
        paper_index(args.input, args.output)
    elif args.command == "crop":
        print(json.dumps(crop_pdf(args.input, args.page, args.box, args.output, args.dpi), ensure_ascii=False))
    elif args.command == "audit":
        audit_pdf(args.deck, args.pdf, args.directory)
    elif args.command == "render":
        print(json.dumps(render_deck(args.deck, args.directory), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, IndexError, TypeError, ValueError, OSError, RuntimeError, zipfile.BadZipFile) as exc:
        print(f"Research deck: {exc}", file=sys.stderr)
        raise SystemExit(1)
