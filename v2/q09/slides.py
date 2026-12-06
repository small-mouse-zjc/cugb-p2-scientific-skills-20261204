"""Template-first PowerPoint refitting. All examples and content come from the caller.

inspect TEMPLATE.pptx REPORT.json; extract START.pptx PLAN.json
build PLAN.json OUT.pptx --template TEMPLATE.pptx; render OUT.pptx PREVIEW_DIR
"""
import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

EMU = 914400
NS = {'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}
TITLE_TYPES = {1, 3, 5}
CONTENT_TYPES = {2, 4, 6, 7, 8, 9, 11, 12, 17, 18}
FOOTER_TYPES = {13, 15, 16}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def layouts(deck):
    # A presentation can have more than one master. Indices are global and stable.
    return [layout for master in deck.slide_masters for layout in master.slide_layouts]


def box(shape):
    return [round(v / EMU, 5) for v in (shape.left, shape.top, shape.width, shape.height)]


def ph_type(shape):
    return int(shape.placeholder_format.type) if shape.is_placeholder else None


def is_content(shape):
    return ph_type(shape) in CONTENT_TYPES and ph_type(shape) not in FOOTER_TYPES


def xml_hash(element):
    return hashlib.sha256(etree.tostring(element)).hexdigest()


def theme_info(path):
    result = []
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if name.startswith('ppt/theme/') and name.endswith('.xml'):
                root = etree.fromstring(archive.read(name))
                colors = {}
                for element in root.findall('.//a:clrScheme/*', NS):
                    child = element[0] if len(element) else None
                    if child is not None:
                        colors[etree.QName(element).localname] = dict(child.attrib)
                fonts = {kind: [dict(x.attrib) for x in root.findall(f'.//a:{kind}/*', NS)]
                         for kind in ('majorFont', 'minorFont')}
                result.append({'part': name, 'fonts': fonts, 'colors': colors,
                               'sha256': hashlib.sha256(archive.read(name)).hexdigest()})
    return result


def inherited_shapes(shape, slide):
    chain = [shape]
    if shape.is_placeholder:
        idx = shape.placeholder_format.idx
        match = next((p for p in slide.slide_layout.placeholders if p.placeholder_format.idx == idx), None)
        if match is not None:
            chain.append(match)
        typ = ph_type(shape)
        match = next((p for p in slide.slide_layout.slide_master.placeholders
                      if ph_type(p) == typ or (typ in TITLE_TYPES and ph_type(p) in TITLE_TYPES)), None)
        if match is not None:
            chain.append(match)
    return chain


def text_size(shape, slide, role):
    for candidate in inherited_shapes(shape, slide):
        # Font proxy access can create empty XML properties on inherited layouts.
        # Read the attributes directly so inspection never mutates the template.
        values = candidate._element.xpath('.//a:p/a:r/a:rPr/@sz | .//a:p/a:pPr/a:defRPr/@sz')
        if values:
            return int(values[0]) / 100
        values = candidate._element.xpath('.//a:lvl1pPr/a:defRPr/@sz')
        if values:
            return int(values[0]) / 100
    style = 'titleStyle' if role == 'title' else 'bodyStyle'
    values = slide.slide_layout.slide_master._element.xpath(f'.//p:{style}/a:lvl1pPr/a:defRPr/@sz')
    return int(values[0]) / 100 if values else (28 if role == 'title' else 20)


def inspect(path, out):
    deck = Presentation(path)
    report = {'source_sha256': digest(path), 'slide_size_inches': [deck.slide_width / EMU, deck.slide_height / EMU],
              'themes': theme_info(path), 'masters': [], 'layouts': [], 'slides': []}
    for master in deck.slide_masters:
        report['masters'].append({'part': str(master.part.partname), 'sha256': xml_hash(master._element)})
    for index, layout in enumerate(layouts(deck)):
        report['layouts'].append({'index': index, 'name': layout.name, 'part': str(layout.part.partname),
                                  'master': str(layout.slide_master.part.partname),
                                  'sha256': xml_hash(layout._element),
                                  'placeholders': [{'idx': p.placeholder_format.idx, 'name': p.name,
                                                    'type': str(p.placeholder_format.type), 'box': box(p),
                                                    'text_style_xml': etree.tostring(p._element).decode()}
                                                   for p in layout.placeholders]})
    for number, slide in enumerate(deck.slides, 1):
        report['slides'].append({'page': number, 'layout': slide.slide_layout.name,
                                 'local_artwork': [s.name for s in slide.shapes if not s.is_placeholder],
                                 'shapes': [{'index': i, 'name': s.name, 'box': box(s),
                                             'text': s.text if s.has_text_frame else '',
                                             'type': str(s.shape_type)} for i, s in enumerate(slide.shapes)]})
    save_json(out, report)
    print(json.dumps({'status': 'inspected', 'layouts': len(report['layouts']), 'slides': len(deck.slides)}))


def extract(path, out):
    """Inventory real source objects; unsupported objects stay explicit for native editing."""
    deck = Presentation(path)
    out = Path(out)
    asset_dir = out.parent / (out.stem + '-assets')
    asset_dir.mkdir(parents=True, exist_ok=True)
    plan = {'source_deck': os.path.relpath(Path(path).resolve(), out.parent.resolve()),
            'source_sha256': digest(path), 'required_slides': len(deck.slides), 'slides': []}
    for number, slide in enumerate(deck.slides, 1):
        title = slide.shapes.title
        page = {'source_page': number, 'role': 'cover' if number == 1 else 'body',
                'title': title.text if title is not None else '', 'body': [], 'visuals': [],
                'evidence': [], 'uncertainty': []}
        if slide.has_notes_slide:
            page['notes'] = slide.notes_slide.notes_text_frame.text

        def visit(shapes):
            for shape in shapes:
                if shape == title or ph_type(shape) in FOOTER_TYPES:
                    continue
                if shape.shape_type == 6:
                    page['uncertainty'].append(f'Grouped geometry {shape.name}: preserve with a native editor if scientifically meaningful.')
                    visit(shape.shapes)
                elif shape.has_table:
                    page['visuals'].append({'type': 'table', 'rows': [[c.text for c in r.cells] for r in shape.table.rows],
                                            'source_object': shape.name})
                    if any(c.is_merge_origin or c.is_spanned for r in shape.table.rows for c in r.cells):
                        page['uncertainty'].append(f'Merged cells in {shape.name}: preserve their structure with a native editor.')
                elif shape.has_chart:
                    chart = shape.chart
                    if chart._chartSpace.xpath('.//c:errBars'):
                        page['uncertainty'].append(f'Error bars in {shape.name}: preserve the original native chart and its uncertainty.')
                    elif chart.chart_type not in (XL_CHART_TYPE.COLUMN_CLUSTERED, XL_CHART_TYPE.LINE_MARKERS, XL_CHART_TYPE.LINE):
                        page['uncertainty'].append(f'Unsupported native chart {shape.name}: retain and refit with a native editor.')
                    else:
                        page['visuals'].append({'type': 'bar' if chart.chart_type == XL_CHART_TYPE.COLUMN_CLUSTERED else 'line',
                                                'categories': [c.label for c in chart.plots[0].categories],
                                                'series': [{'name': s.name, 'values': list(s.values)} for s in chart.series],
                                                'source_object': shape.name})
                elif shape.shape_type == 13:
                    image = shape.image
                    target = asset_dir / f'p{number}-shape{shape.shape_id}.{image.ext}'
                    target.write_bytes(image.blob)
                    page['visuals'].append({'type': 'image', 'path': os.path.relpath(target, out.parent),
                                            'source_object': shape.name,
                                            'source_crop': [shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom]})
                    if any((shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom)):
                        page['uncertainty'].append(f'Cropped image {shape.name}: review intended source panel bounds before placing the full image.')
                elif shape.has_text_frame:
                    page['body'].extend(p.text for p in shape.text_frame.paragraphs if p.text)
                    if not shape.is_placeholder:
                        page['uncertainty'].append(f'Text geometry {shape.name}: confirm its reading order and meaning.')
                else:
                    page['uncertainty'].append(f'Native object {shape.name}: inspect and preserve if meaningful.')
        visit(slide.shapes)
        plan['slides'].append(page)
    save_json(out, plan)
    print(json.dumps({'status': 'extracted_for_review', 'slides': len(deck.slides), 'plan': str(out)}))


def choose_layout(deck, page):
    available = layouts(deck)
    if 'layout_index' in page:
        index = int(page['layout_index'])
        if index < 0 or index >= len(available):
            raise ValueError('layout_index is out of range')
        return index, available[index]
    cover = page.get('role') in ('cover', 'title')
    needed = int(bool(page.get('body'))) + len(page.get('visuals', [page['visual']] if page.get('visual') else []))
    def score(layout):
        types = [ph_type(s) for s in layout.placeholders]
        count = sum(is_content(s) for s in layout.placeholders)
        value = 5 * bool(set(types) & TITLE_TYPES)
        value += 30 * (4 in types) if cover else -30 * (4 in types)
        value += 12 if count >= needed else -12 * (needed - count)
        value -= abs(count - max(1, needed))
        return value
    index = max(range(len(available)), key=lambda i: score(available[i]))
    return index, available[index]


def fits(text, shape, size):
    """Conservative geometric warning, never a substitute for the actual rendered page."""
    frame = shape.text_frame
    width = (shape.width - frame.margin_left - frame.margin_right) / 12700
    height = (shape.height - frame.margin_top - frame.margin_bottom) / 12700
    lines = 0
    for paragraph in str(text).split('\n'):
        units = sum(1 if unicodedata.east_asian_width(c) in ('W', 'F') else 0.53 for c in paragraph)
        lines += max(1, math.ceil(units * size / max(width, 1)))
    return lines * size * 1.25 <= height


def fill_text(shape, text, slide, role, warnings, size=None):
    # Reuse the template's paragraph/run properties, including theme references.
    frame = shape.text_frame
    ppr, rpr = None, None
    for candidate in inherited_shapes(shape, slide):
        if not candidate.has_text_frame:
            continue
        first = candidate.text_frame.paragraphs[0]
        if ppr is None and first._p.pPr is not None:
            ppr = deepcopy(first._p.pPr)
        if rpr is None and first.runs and first.runs[0]._r.rPr is not None:
            rpr = deepcopy(first.runs[0]._r.rPr)
    base = size or text_size(shape, slide, role)
    selected = base
    minimum = min(base, 18 if role == 'title' else 16)
    while selected > minimum and not fits(text, shape, selected):
        selected -= 1
    if not fits(text, shape, selected):
        warnings.append(f'{shape.name}: text may overflow; shorten wording or choose a larger slot, then render.')
    frame.clear()
    frame.word_wrap = True
    for i, line in enumerate(str(text).split('\n')):
        paragraph = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        if ppr is not None:
            if paragraph._p.pPr is not None:
                paragraph._p.remove(paragraph._p.pPr)
            paragraph._p.insert(0, deepcopy(ppr))
        run = paragraph.add_run()
        run.text = line
        if rpr is not None:
            run._r.insert(0, deepcopy(rpr))
        if selected != base or size is not None:
            run.font.size = Pt(selected)
    return {'template_size_pt': base, 'used_size_pt': selected, 'box': box(shape)}


def add_text(slide, bounds, text, role, warnings, donor=None, size=None):
    shape = slide.shapes.add_textbox(*[Inches(v) for v in bounds])
    if donor is not None and donor.has_text_frame:
        old = shape._element.find('{http://schemas.openxmlformats.org/presentationml/2006/main}txBody')
        shape._element.replace(old, deepcopy(donor.text_frame._txBody))
    fill_text(shape, text, slide, role, warnings, size=size)
    return shape


def content_slots(slide, page, W, H, warnings):
    content = sorted([s for s in slide.placeholders if is_content(s)], key=lambda s: (s.left, s.top))
    count = int(bool(page.get('body'))) + len(page.get('visuals', []))
    if count == 0:
        return []
    if len(content) >= count:
        # Prefer the subtitle on a cover and actual content/picture containers elsewhere.
        if page.get('role') in ('cover', 'title'):
            content.sort(key=lambda s: ph_type(s) != 4)
        return [(box(s), s) for s in content[:count]]
    if content:
        region = box(max(content, key=lambda s: s.width * s.height))
        donor = content[0]
    else:
        titles = [s for s in slide.placeholders if ph_type(s) in TITLE_TYPES]
        top = max((s.top + s.height for s in titles), default=int(H * .15 * EMU)) / EMU + H * .03
        region = [W * .06, top, W * .88, H * .90 - top]
        donor = None
        warnings.append('Layout has no content slot; derived a fallback inside the title/footer margins.')
    if region[2] <= 0 or region[3] <= 0:
        raise ValueError('Template has no usable content area')
    # Split the actual template content region; no fixed inch coordinates.
    columns = count if count <= 2 else 2
    rows = math.ceil(count / columns)
    gap = min(W, H) * .025
    width = (region[2] - gap * (columns - 1)) / columns
    height = (region[3] - gap * (rows - 1)) / rows
    return [([region[0] + (i % columns) * (width + gap), region[1] + (i // columns) * (height + gap), width, height], donor)
            for i in range(count)]


def add_visual(slide, visual, base, bounds, donor, warnings):
    caption = str(visual.get('caption', ''))
    bounds = list(visual.get('box', bounds))
    x, y, w, h = bounds
    cap_h = min(.45, h * .16) if caption else 0
    usable = h - cap_h
    if min(w, usable) <= 0:
        raise ValueError('Visual slot must have positive width and height')
    coords = [Inches(v) for v in (x, y, w, usable)]
    kind = visual['type']
    if kind == 'image':
        from PIL import Image
        path = (base / visual['path']).resolve()
        with Image.open(path) as image:
            ratio = image.width / image.height
        iw, ih = min(w, usable * ratio), min(usable, w / ratio)
        shape = slide.shapes.add_picture(str(path), Inches(x + (w-iw)/2), Inches(y + (usable-ih)/2), Inches(iw), Inches(ih))
    elif kind == 'table':
        rows = visual['rows']
        if not rows or len({len(row) for row in rows}) != 1:
            raise ValueError('Table rows must be nonempty and rectangular')
        shape = slide.shapes.add_table(len(rows), len(rows[0]), *coords)
        table_size = min(20, text_size(donor, slide, 'body')) if donor is not None else 18
        if usable * 72 / len(rows) < table_size * 1.6:
            warnings.append('Table rows are too short for the template typography; enlarge the slot or simplify the table.')
        for ri, row in enumerate(rows):
            for ci, value in enumerate(row):
                cell = shape.table.cell(ri, ci)
                cell.text = str(value)
                for paragraph in cell.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(table_size)
        if len(rows) * .28 > usable:
            warnings.append('Table is dense for its template slot; split or shorten it and inspect the render.')
    elif kind in ('bar', 'line'):
        data = CategoryChartData()
        data.categories = visual['categories']
        for series in visual['series']:
            if len(series['values']) != len(visual['categories']):
                raise ValueError('Chart categories and values differ in length')
            data.add_series(series['name'], series['values'])
        chart_kind = XL_CHART_TYPE.COLUMN_CLUSTERED if kind == 'bar' else XL_CHART_TYPE.LINE_MARKERS
        shape = slide.shapes.add_chart(chart_kind, *coords, data)
        shape.chart.has_legend = len(visual['series']) > 1
    else:
        raise ValueError('Unsupported visual type; preserve the original with a native editor: ' + kind)
    if caption:
        add_text(slide, [x, y + usable + .02, w, max(.15, cap_h - .02)], caption, 'body', warnings, donor, size=11)
    return shape


def add_footers(slide, page, number):
    existing = {ph_type(s) for s in slide.placeholders}
    candidates = list(slide.slide_layout.placeholders) + list(slide.slide_layout.slide_master.placeholders)
    for source in candidates:
        typ = ph_type(source)
        if typ not in FOOTER_TYPES or typ in existing:
            continue
        # Do not make an empty/disabled latent placeholder suddenly visible.
        if not source.has_text_frame or not source.text.strip():
            continue
        clone = deepcopy(source._element)
        for node in clone.xpath('.//p:cNvPr'):
            node.set('id', str(slide.shapes._next_shape_id))
        slide.shapes._spTree.insert_element_before(clone, 'p:extLst')
        if typ == 13:
            for node in clone.xpath('.//a:t'):
                node.text = str(number)
        elif typ == 15 and page.get('footer') is not None:
            for i, node in enumerate(clone.xpath('.//a:t')):
                node.text = str(page['footer']) if i == 0 else ''
        existing.add(typ)


def build(plan_file, target, template):
    plan_file = Path(plan_file)
    plan = json.loads(plan_file.read_text(encoding='utf-8'))
    pages = plan['slides']
    if not pages or (plan.get('required_slides') is not None and len(pages) != plan['required_slides']):
        raise ValueError('Slide count differs from required_slides or is empty')
    deck = Presentation(template)
    W, H = deck.slide_width / EMU, deck.slide_height / EMU
    original_ids = list(deck.slides._sldIdLst)
    report = {'plan_sha256': digest(plan_file), 'template_sha256': digest(template),
              'source_sha256': plan.get('source_sha256'), 'slide_size_inches': [W, H],
              'themes': theme_info(template), 'pages': [], 'status': 'built_pending_render_review'}
    if plan.get('source_deck'):
        source = (plan_file.parent / plan['source_deck']).resolve()
        actual_hash = digest(source)
        if plan.get('source_sha256') and actual_hash != plan['source_sha256']:
            raise ValueError('Source deck changed since extraction')
        report['source_sha256'] = actual_hash
        report['source_pages'] = len(Presentation(source).slides)
        if any('source_page' not in page for page in pages):
            raise ValueError('Every adapted page needs source_page')
        if any(not isinstance(page['source_page'], int) or not 1 <= page['source_page'] <= report['source_pages'] for page in pages):
            raise ValueError('source_page is outside the original deck')
        report['unmapped_source_pages'] = sorted(set(range(1, report['source_pages'] + 1)) - {p['source_page'] for p in pages})
    for number, page in enumerate(pages, 1):
        page = dict(page)
        page['visuals'] = page.get('visuals', [page['visual']] if page.get('visual') else [])
        index, layout = choose_layout(deck, page)
        slide = deck.slides.add_slide(layout)
        warnings = list(page.get('uncertainty', []))
        titles = [s for s in slide.placeholders if ph_type(s) in TITLE_TYPES]
        title = titles[0] if titles else slide.shapes.add_textbox(Inches(W*.06), Inches(H*.04), Inches(W*.88), Inches(H*.12))
        title_style = fill_text(title, page['title'], slide, 'title', warnings)
        slots = content_slots(slide, page, W, H, warnings)
        used = []
        position = 0
        if page.get('body'):
            text = '\n'.join(str(s) for s in page['body']) if isinstance(page['body'], list) else str(page['body'])
            bounds, donor = slots[position]
            position += 1
            # Use the actual placeholder when its geometry is unchanged.
            if donor is not None and box(donor) == bounds:
                shape = donor
                body_style = fill_text(shape, text, slide, 'body', warnings)
            else:
                shape = add_text(slide, bounds, text, 'body', warnings, donor)
                body_style = {'box': bounds, 'template_size_pt': text_size(shape, slide, 'body')}
            used.append(shape)
        else:
            body_style = None
        for visual in page['visuals']:
            bounds, donor = slots[position]
            position += 1
            used.append(add_visual(slide, visual, plan_file.parent, bounds, donor, warnings))
        # Clear unused prompt text but keep all template artwork on master/layout.
        for placeholder in list(slide.placeholders):
            if is_content(placeholder) and placeholder not in used:
                placeholder._element.getparent().remove(placeholder._element)
        add_footers(slide, page, number)
        evidence = page.get('evidence', [])
        note_parts = [str(page.get('notes', ''))]
        if evidence:
            note_parts.append('Sources: ' + '; '.join(map(str, evidence)))
        if page.get('transition'):
            note_parts.append('Transition: ' + str(page['transition']))
        slide.notes_slide.notes_text_frame.text = '\n'.join(s for s in note_parts if s)
        for shape in slide.shapes:
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > deck.slide_width + 1000 or shape.top + shape.height > deck.slide_height + 1000:
                warnings.append(f'{shape.name}: outside page bounds')
        report['pages'].append({'page': number, 'source_page': page.get('source_page'), 'role': page.get('role'),
                                'title': page['title'], 'layout_index': index, 'layout': layout.name,
                                'layout_part': str(layout.part.partname), 'layout_sha256': xml_hash(layout._element),
                                'master_part': str(layout.slide_master.part.partname),
                                'master_sha256': xml_hash(layout.slide_master._element),
                                'title_style': title_style, 'body_style': body_style, 'evidence': evidence,
                                'visuals': [{k: v for k, v in x.items() if k != 'series'} for x in page['visuals']],
                                'seconds': page.get('seconds'), 'warnings': warnings})
    for slide_id in original_ids:
        deck.part.drop_rel(slide_id.rId)
        deck.slides._sldIdLst.remove(slide_id)
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    deck.save(target)
    report['deck_sha256'] = digest(target)
    report['warning_count'] = sum(len(p['warnings']) for p in report['pages'])
    save_json(str(target) + '.report.json', report)
    print(json.dumps({'status': report['status'], 'slides': len(pages), 'warnings': report['warning_count'], 'output': str(target)}))


def render(presentation, destination):
    """Bound renderer runtime and keep the editable PPTX even on export failure."""
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    presentation = Path(presentation).resolve()
    pdf = destination / (presentation.stem + '.pdf')
    report = {'presentation_sha256': digest(presentation), 'status': 'failed', 'pdf': None, 'pngs': []}
    try:
        # Never mistake an old PDF for a newly completed render.
        if pdf.exists():
            pdf.unlink()
        for stale in destination.glob('slide-[0-9][0-9]*.png'):
            stale.unlink()
        soffice = shutil.which('soffice') or shutil.which('libreoffice')
        if soffice:
            profile = destination / '.lo-profile'
            run = subprocess.run([soffice, '-env:UserInstallation=' + profile.as_uri(), '--headless', '--convert-to', 'pdf',
                                  '--outdir', str(destination), str(presentation)], timeout=120, capture_output=True, text=True)
            report['renderer'] = 'LibreOffice'
        elif sys.platform == 'win32':
            script = ('$app=$null; $deck=$null; try {$app=New-Object -ComObject PowerPoint.Application; '
                      '$deck=$app.Presentations.Open($env:SLIDE_SOURCE,$true,$false,$false); '
                      '$deck.SaveAs($env:SLIDE_PDF,32)} finally {if ($deck) {$deck.Close()}; if ($app) {$app.Quit()}}')
            env = dict(os.environ, SLIDE_SOURCE=str(presentation), SLIDE_PDF=str(pdf))
            run = subprocess.run(['powershell', '-NoProfile', '-Command', script], env=env, timeout=120, capture_output=True, text=True)
            report['renderer'] = 'PowerPoint'
        else:
            raise RuntimeError('No Office PDF renderer available; preserve PPTX and report partial output.')
        if run.returncode or not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError('PDF export failed: ' + (run.stderr or run.stdout)[-1200:])
        report['pdf'] = str(pdf)
        try:
            import pymupdf
        except ImportError:
            report['status'] = 'pdf_created_png_unavailable'
            report['uncertainty'] = 'Install PyMuPDF for page count and PNG inspection.'
        else:
            with pymupdf.open(pdf) as document:
                if len(document) != len(Presentation(presentation).slides):
                    raise RuntimeError('PDF page count differs from editable deck')
                for number, page in enumerate(document, 1):
                    image = destination / f'slide-{number:02}.png'
                    page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False).save(image)
                    report['pngs'].append(str(image))
            report['status'] = 'rendered_pending_visual_review'
    except Exception as error:
        report['error'] = str(error)
        save_json(destination / 'render-report.json', report)
        raise
    save_json(destination / 'render-report.json', report)
    print(json.dumps(report))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    for mode in ('inspect', 'extract', 'build', 'render'):
        sub = modes.add_parser(mode)
        sub.add_argument('source')
        sub.add_argument('target')
        if mode == 'build':
            sub.add_argument('--template', required=True)
    args = parser.parse_args()
    if args.mode == 'build':
        build(args.source, args.target, args.template)
    else:
        globals()[args.mode](args.source, args.target)


if __name__ == '__main__':
    main()
