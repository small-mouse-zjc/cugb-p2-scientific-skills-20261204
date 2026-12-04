"""Compose a one-page graphical abstract with live type and evidence-linked marks."""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import unicodedata
import warnings
from decimal import Decimal
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties, findfont
from matplotlib.ft2font import FT2Font
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle


MM_PER_INCH = 25.4
ROLES = ("question", "method", "result", "conclusion")
ROLE_LABELS = {
    "en": ("Research question", "Approach", "Key result", "Interpretation"),
    "zh": ("研究问题", "方法", "核心结果", "结论与边界"),
}
INK = "#192738"
MUTED = "#4b5967"
EDGE = "#c7d1d8"
ACCENTS = ("#2c607b", "#356d65", "#134f75", "#785540")
PALE = ("#f7fafc", "#f4faf7", "#edf6fd", "#fcf8f3")


def marked_text(value, context, index):
    text, ref = value["text"].strip(), value["ref"]
    if not text or ref not in index:
        raise ValueError(f"{context}: supply nonempty text and an existing evidence ref")
    return text


def numeric(value, context):
    try:
        num = Decimal(str(value))
        if num.is_finite() and math.isfinite(float(num)):
            return float(num)
    except (TypeError, ValueError, ArithmeticError):
        pass
    raise ValueError(f"{context}: value must be finite and supplied as displayed")


def validate(spec, directory):
    references = spec["sources"]
    if not isinstance(references, dict) or not references:
        raise ValueError("Provide a source index")
    evidence = {}
    for key, ref in references.items():
        if not isinstance(key, str) or not ref.get("locator") or not (
            ref.get("file") or ref.get("doi") or ref.get("url")
        ):
            raise ValueError(f"Source {key}: require a locator and file, DOI or URL")
        evidence[key] = dict(ref)
        if ref.get("file"):
            path = directory / ref["file"]
            if not path.is_file():
                raise ValueError(f"Source file missing: {ref['file']}")
            with path.open("rb") as source:
                evidence[key]["sha256"] = hashlib.file_digest(source, "sha256").hexdigest()
    if set(spec["panels"]) != set(ROLES):
        raise ValueError("Require question, method, result and conclusion panels")
    marked_text(spec["title"], "title", evidence)
    for role in ROLES:
        panel = spec["panels"][role]
        marked_text(panel["claim"], role, evidence)
        for item in panel.get("items", []):
            marked_text(item, role + " item", evidence)
        if len(panel.get("items", [])) > 5:
            raise ValueError(f"{role}: distill the material to no more than five supporting elements")
    method = spec["panels"]["method"]
    if "sequence" in method:
        sequence = method["sequence"]
        if len(method.get("items", [])) < 2 or sequence.get("ref") not in evidence:
            raise ValueError("A sequence needs explicitly ordered items and a source for their order")
    result = spec["panels"]["result"]
    chart = result.get("comparison")
    if chart is not None:
        if not chart.get("measure") or not chart.get("unit") or chart.get("ref") not in evidence:
            raise ValueError("Comparison needs a common measure, unit and source context")
        values = chart["values"]
        if len(values) < 2 or len(values) > 5 or len({item["label"] for item in values}) != len(values):
            raise ValueError("Comparison needs 2–5 distinct labels")
        for item in values:
            if not str(item["label"]).strip() or item["ref"] not in evidence:
                raise ValueError("Each value needs a label and source")
            numeric(item["value"], item["label"])
    for index, note in enumerate(spec.get("notes", [])):
        marked_text(note, f"note {index + 1}", evidence)
    return evidence


def font_for(text, preferred):
    font_names = ([preferred] if preferred else [
        "Noto Sans CJK SC", "Microsoft YaHei", "DengXian", "Source Han Sans SC", "Arial", "DejaVu Sans"
    ])
    needed = {ord(char) for char in text if not char.isspace() and unicodedata.category(char) != "Cf"}
    best = (None, needed)
    for family in font_names:
        try:
            path = findfont(FontProperties(family=family), fallback_to_default=False)
        except ValueError:
            continue
        available = FT2Font(path).get_charmap()
        missing = needed - available.keys()
        if best[0] is None or len(missing) < len(best[1]):
            best = (family, missing)
        if not missing:
            break
    if best[0] is None:
        raise ValueError(f"Requested font unavailable: {preferred}")
    return best


class Page:
    def __init__(self, width, height, font):
        self.width, self.height, self.font = width, height, font
        self.figure = Figure(figsize=(width / MM_PER_INCH, height / MM_PER_INCH), dpi=100,
                             facecolor="white")
        self.canvas = FigureCanvasAgg(self.figure)
        self.ax = self.figure.add_axes([0, 0, 1, 1], xlim=(0, width), ylim=(height, 0), frameon=False)
        self.ax.set_axis_off()
        self.renderer = self.canvas.get_renderer()

    def text_width(self, line, pt, weight):
        font = FontProperties(family=self.font, size=pt, weight=weight)
        pixels, _, _ = self.renderer.get_text_width_height_descent(line, font, False)
        return pixels * MM_PER_INCH / self.figure.dpi

    def lines(self, value, width, pt, weight):
        # Prefer whole Latin words and allow CJK line breaks between characters.
        token_re = r"[\u3400-\u9fff\uf900-\ufaff]|\s+|[^\s\u3400-\u9fff\uf900-\ufaff]+"
        lines = []
        for paragraph in value.splitlines():
            current = ""
            for token in re.findall(token_re, paragraph):
                if self.text_width(current + token, pt, weight) <= width:
                    current += token
                else:
                    if current.strip():
                        lines.append(current.strip())
                        current = ""
                    for char in token.lstrip():
                        if self.text_width(current + char, pt, weight) > width and current:
                            lines.append(current.strip())
                            current = ""
                        current += char
            lines.append(current.strip())
        return lines

    def text(self, lines, x, y, pt, limit=None, weight="normal", color=INK, draw=True, key=None, ha="left"):
        if isinstance(lines, str):
            lines = self.lines(lines, limit, pt, weight) if limit is not None else [lines]
        line_mm = pt / 72 * MM_PER_INCH * 1.22
        if draw:
            for index, line in enumerate(lines):
                artist = self.ax.text(x, y + line_mm * index, line, fontfamily=self.font, fontsize=pt,
                                      weight=weight, color=color, va="top", ha=ha)
                if key:
                    artist.set_gid(key if not index else f"{key}-line-{index + 1}")
        return y + line_mm * len(lines)

    def rect(self, x, y, w, h, color, stroke="none", radius=0, key=None):
        if radius:
            artist = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                                    facecolor=color, edgecolor=stroke, linewidth=.55)
        else:
            artist = Rectangle((x, y), w, h, facecolor=color, edgecolor=stroke, linewidth=.55)
        self.ax.add_patch(artist)
        artist.set_gid(key)

    def arrow(self, bounds, color, key):
        arrow = FancyArrowPatch(*bounds, arrowstyle="-|>", mutation_scale=8, lw=.75, color=color)
        arrow.set_gid(key)
        self.ax.add_patch(arrow)


def chart_rows(page, chart, x, y, width, accent, draw, records):
    lead = f'{chart["measure"]} ({chart["unit"]})'
    y = page.text(lead, x, y, 8.0, width, "bold", MUTED, draw, "compare-measure") + 1.2
    rows = chart["values"]
    values = [numeric(row["value"], row["label"]) for row in rows]
    front = min(width * .37, max(width * .23, max(page.text_width(row["label"], 7.5, "normal") for row in rows) + 2))
    end = max(page.text_width(str(row["value"]), 7.8, "bold") for row in rows) + 2
    low, high = min(0, *values), max(0, *values)
    span = high - low or 1
    lane = max(9, width - front - end - 2)
    lane_x = x + front + 1
    zero = lane_x + (0 - low) / span * lane
    start = y
    for index, (row, value) in enumerate(zip(rows, values), start=1):
        key = f"compare-value-{index}"
        label = page.lines(row["label"], front - 1, 7.5, "normal")
        step = max(5.5, len(label) * 3.23 + 1.0)
        page.text(label, x, y + .25, 7.5, draw=draw, key=key + "-label")
        if draw:
            point = lane_x + (value - low) / span * lane
            if value:
                page.rect(min(zero, point), y + .35, abs(point - zero), 2.9, accent, key=key)
            else:
                marker = Circle((point, y + 1.82), .44, color=accent)
                marker.set_gid(key)
                page.ax.add_patch(marker)
            records.append({"id": key, "ref": row["ref"], "value": row["value"],
                            "unit": chart["unit"], "measure": chart["measure"]})
        page.text(str(row["value"]), x + width, y + .17, 7.8, weight="bold", draw=draw,
                  key=key + "-number", ha="right")
        y += step
    if draw:
        baseline = page.ax.plot([zero, zero], [start -.15, y - 1.3], color=MUTED, lw=.55)[0]
        baseline.set_gid("compare-zero")
        records.append({"id": "compare-measure", "ref": chart["ref"]})
    return y


def panel(page, spec, role, index, box, label, pt, draw, records):
    x, y, w, h = box
    accent = ACCENTS[index]
    if draw:
        page.rect(x, y, w, h, PALE[index], EDGE, radius=2, key=f"{role}-panel")
        page.rect(x + 3.1, y + 3.3, 1.2, 4.1, accent, radius=.5)
    inner_x = x + 6.0
    width = w - 10.0
    cursor = page.text(label, inner_x, y + 3.1, 8.0, width, "bold", accent, draw, f"{role}-heading") + 1.6
    claim = spec["claim"]
    cursor = page.text(claim["text"], inner_x, cursor, pt, width, "bold", INK, draw, f"{role}-claim") + 1.7
    if draw:
        records.append({"id": f"{role}-claim", "ref": claim["ref"]})
    sequence = spec.get("sequence")
    for item_index, item in enumerate(spec.get("items", []), start=1):
        key = f"{role}-item-{item_index}"
        if draw:
            bullet = Circle((inner_x + .75, cursor + 1.6), .66, fc=accent, ec="none")
            bullet.set_gid(key + "-mark")
            page.ax.add_patch(bullet)
            records.append({"id": key, "ref": item["ref"]})
            if sequence and item_index < len(spec["items"]):
                records.append({"id": key + "-arrow", "ref": sequence["ref"]})
        next_y = page.text(item["text"], inner_x + 3.0, cursor, max(7.5, pt - 1.7),
                           width - 3.0, color=MUTED, draw=draw, key=key)
        if draw and sequence and item_index < len(spec["items"]):
            page.arrow(((inner_x + .75, cursor + 2.3), (inner_x + .75, next_y + 1.55)), accent, key + "-arrow")
        cursor = next_y + (1.3 if sequence else .75)
    if spec.get("comparison"):
        cursor = chart_rows(page, spec["comparison"], inner_x, cursor + .75, width, accent, draw, records)
    return cursor - y + 3.3


def prepare_layout(page, spec, labels):
    width, height = page.width, page.height
    span = width - 12
    title = spec["title"]["text"]
    for title_pt in (19, 17, 15, 13):
        title_lines = page.lines(title, span, title_pt, "bold")
        if len(title_lines) <= 2:
            break
    else:
        raise ValueError("Title exceeds two readable lines. Shorten while preserving the source claim.")
    start = page.text(title_lines, 6, 4.3, title_pt, weight="bold", draw=False) + 3.5
    foot = 3.5
    for note in spec.get("notes", []):
        foot = page.text(note["text"], 6, foot, 7.2, span, color=MUTED, draw=False) + .6
    span_y = height - start - foot
    gap = 3.6
    min_widths = (48, 2 * 48 + gap)
    candidates = []
    for font_pt in (11.0, 10.2, 9.4, 8.8):
        for column_count, weights in ((2, (.46, .54)), (2, (.50, .50)), (4, (.23, .25, .29, .23))):
            widths = [(span - gap * (column_count - 1)) * weight for weight in weights]
            if min(widths) < 41 or span < min_widths[column_count == 4]:
                continue
            need = []
            for index, role in enumerate(ROLES):
                need.append(panel(page, spec["panels"][role], role, index, (0, 0, widths[index % column_count], 0),
                                  labels[index], font_pt, False, []))
            row_need = [max(need[i:i + column_count]) for i in range(0, len(need), column_count)]
            remaining = span_y - sum(row_need) - gap * (len(row_need) - 1)
            if remaining < 0:
                continue
            row_heights = [r + remaining / len(row_need) for r in row_need]
            sections = []
            for index in range(4):
                row, column = divmod(index, column_count)
                position = (6 + sum(widths[:column]) + gap * column,
                            start + sum(row_heights[:row]) + gap * row)
                sections.append((*position, widths[column], row_heights[row]))
            balance = max(need) - min(need)
            candidates.append((font_pt, -balance, sections, column_count))
        if candidates:
            break
    if not candidates:
        raise ValueError("Content exceeds the readable canvas. Remove detail, move it to the audit, or enlarge the canvas.")
    font_pt, _, boxes, columns = max(candidates, key=lambda item: item[:2])
    return title_lines, title_pt, foot, font_pt, boxes, columns


def compose(spec, base, stage):
    evidence = validate(spec, base)
    width, height = spec.get("size_mm", [185, 108])
    dpi = int(spec.get("dpi", 300))
    if not (100 <= width <= 500 and 70 <= height <= 320 and 72 <= dpi <= 1200):
        raise ValueError("Use canvas width 100–500 mm, height 70–320 mm and DPI 72–1200")
    labels = ROLE_LABELS[spec.get("language", "en")]
    content = [value for value in re.findall(r'"([^"]+)"', json.dumps(
        {"title": spec["title"], "panels": spec["panels"], "notes": spec.get("notes", [])}, ensure_ascii=False
    ))]
    font, missing = font_for(" ".join((*labels, *content)), spec.get("font"))
    matplotlib.rcParams.update({"svg.hashsalt": "abstract-evidence-v1", "svg.fonttype": "none", "pdf.fonttype": 42})
    page = Page(width, height, font)
    records = [{"id": "abstract-title", "ref": spec["title"]["ref"]}]
    title, title_pt, foot, pt, boxes, columns = prepare_layout(page, spec, labels)
    page.text(title, 6, 4.3, title_pt, weight="bold", key="abstract-title")
    for index, (role, box) in enumerate(zip(ROLES, boxes)):
        panel(page, spec["panels"][role], role, index, box, labels[index], pt, True, records)
    if foot > 3.5:
        y = height - foot + 1.2
        for index, note in enumerate(spec["notes"], start=1):
            key = f"footnote-{index}"
            y = page.text(note["text"], 6, y, 7.2, width - 12, color=MUTED, key=key) + .6
            records.append({"id": key, "ref": note["ref"]})
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        page.figure.savefig(stage / "abstract.svg", metadata={"Date": None})
        page.figure.savefig(stage / "abstract.pdf", metadata={"CreationDate": None, "ModDate": None})
        page.figure.savefig(stage / "abstract.png", dpi=dpi)
    svg = (stage / "abstract.svg").read_text(encoding="utf-8")
    if "<text" not in svg or any(f'id="{record["id"]}"' not in svg for record in records):
        raise ValueError("Editable text or a recorded visual element did not survive SVG export")
    uncertain = sorted({str(warning.message) for warning in captured if "Glyph" in str(warning.message)})
    if missing:
        uncertain.append("Font coverage warning for " + ", ".join(f"U+{char:04X}" for char in sorted(missing)))
    return {
        "case_id": spec.get("case_id"), "main_result": "abstract.svg",
        "status": "partial" if uncertain or spec.get("uncertainty") else "completed",
        "sources": evidence, "evidence": records, "changes": spec.get("changes", []),
        "uncertainty": uncertain + spec.get("uncertainty", []),
        "export": {"files": ["abstract.svg", "abstract.pdf", "abstract.png"],
                   "size_mm": [width, height], "dpi": dpi, "font": font, "color_model": "RGB"},
        "layout": {"columns": columns, "claim_font_pt": pt, "panels_mm": dict(zip(ROLES, boxes))},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    config = json.loads(args.spec.read_text(encoding="utf-8-sig"))
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.output) as staging:
        stage = Path(staging)
        audit = compose(config, args.spec.resolve().parent, stage)
        for key, value in (("abstract-spec.json", config), ("abstract-audit.json", audit)):
            (stage / key).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        for file in stage.iterdir():
            os.replace(file, args.output / file.name)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, ImportError) as error:
        sys.exit(str(error) or type(error).__name__)
