"""Build or revise native PowerPoint slides from a short evidence plan.

Usage: python slides.py inspect TEMPLATE.pptx OUT.json
       python slides.py build PLAN.json OUT.pptx [--template TEMPLATE.pptx]
       python slides.py revise START.pptx EDITS.json OUT.pptx
       python slides.py render PRESENTATION.pptx OUT_DIR
Requires python-pptx; render uses LibreOffice or Microsoft PowerPoint.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def inspect(path, out):
    deck = Presentation(path)
    report = {'source_sha256': digest(path), 'slide_size_inches': [deck.slide_width / 914400, deck.slide_height / 914400],
              'masters': len(deck.slide_masters), 'layouts': [], 'slides': []}
    for index, layout in enumerate(deck.slide_layouts):
        report['layouts'].append({'index': index, 'name': layout.name,
                                  'placeholders': [{'idx': p.placeholder_format.idx, 'name': p.name, 'type': str(p.placeholder_format.type),
                                                    'box': [round(v / 914400, 2) for v in (p.left, p.top, p.width, p.height)]}
                                                   for p in layout.placeholders]})
    for number, slide in enumerate(deck.slides, 1):
        report['slides'].append({'page': number, 'layout': slide.slide_layout.name,
                                 'shapes': [{'index': i, 'name': shape.name, 'text': shape.text[:200] if shape.has_text_frame else '',
                                             'type': str(shape.shape_type)} for i, shape in enumerate(slide.shapes)]})
    Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'layouts': len(report['layouts']), 'slides': len(report['slides'])}))


def blank_layout(deck):
    for layout in deck.slide_layouts:
        if 'blank' in layout.name.lower():
            return layout
    return deck.slide_layouts[-1]


def clear_example_slides(deck):
    for slide_id in list(deck.slides._sldIdLst):
        deck.part.drop_rel(slide_id.rId)
        deck.slides._sldIdLst.remove(slide_id)


def write_text(box, text, size, bold=False, color=None):
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.08)
    frame.margin_right = Inches(0.08)
    frame.margin_top = Inches(0.03)
    frame.margin_bottom = Inches(0.03)
    for index, line in enumerate(str(text).split('\n')):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.text = line
        p.space_after = Pt(7)
        for run in p.runs:
            run.font.size = Pt(size)
            run.font.bold = bold
            if color:
                run.font.color.rgb = RGBColor(*color)


def find_placeholder(slide, kind):
    candidates = []
    for shape in slide.placeholders:
        typ = str(shape.placeholder_format.type)
        if kind == 'title' and ('TITLE' in typ or 'CENTER_TITLE' in typ):
            candidates.append(shape)
        if kind == 'body' and any(t in typ for t in ('BODY', 'OBJECT', 'CONTENT', 'TEXT')):
            candidates.append(shape)
        if kind == 'subtitle' and 'SUBTITLE' in typ:
            candidates.append(shape)
    return max(candidates, key=lambda shape: shape.width * shape.height) if candidates else None


def add_chart(slide, visual, x, y, w, h):
    data = CategoryChartData()
    data.categories = visual['categories']
    for series in visual['series']:
        data.add_series(series['name'], series['values'])
    kind = XL_CHART_TYPE.COLUMN_CLUSTERED if visual.get('type') == 'bar' else XL_CHART_TYPE.LINE_MARKERS
    chart = slide.shapes.add_chart(kind, x, y, w, h, data).chart
    chart.has_legend = len(visual['series']) > 1
    chart.value_axis.has_major_gridlines = True


def add_visual(slide, visual, base, canvas):
    x, y, w, h = [Inches(v) for v in canvas]
    if visual['type'] == 'image':
        path = (base / visual['path']).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        from PIL import Image
        with Image.open(path) as image:
            ratio = image.width / image.height
        if w / h > ratio:
            x += int((w - h * ratio) / 2)
            w = int(h * ratio)
        else:
            y += int((h - w / ratio) / 2)
            h = int(w / ratio)
        slide.shapes.add_picture(str(path), x, y, width=w, height=h)
    elif visual['type'] == 'table':
        rows = visual['rows']
        table = slide.shapes.add_table(len(rows), max(map(len, rows)), x, y, w, h).table
        for ri, row in enumerate(rows):
            for ci, value in enumerate(row):
                cell = table.cell(ri, ci)
                cell.text = str(value)
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(15 if ri == 0 else 13)
                        run.font.bold = ri == 0
    elif visual['type'] in {'bar', 'line'}:
        add_chart(slide, visual, x, y, w, h)
    else:
        raise ValueError('Unsupported visual type: ' + visual['type'])


def choose_layout(deck, page):
    if 'layout_index' in page:
        return deck.slide_layouts[int(page['layout_index'])]
    role = page.get('role', 'body').lower()
    words = ('title', 'cover') if role in {'cover', 'title'} else ('two content', 'picture') if page.get('visual') else ('title and content', 'content')
    for word in words:
        for layout in deck.slide_layouts:
            if word in layout.name.lower():
                return layout
    return blank_layout(deck)


def make_notes(page):
    evidence = ', '.join(str(e) for e in page.get('evidence', []))
    parts = [page.get('notes', ''), 'Sources: ' + evidence if evidence else '',
             'Transition: ' + page.get('transition', '') if page.get('transition') else '']
    return '\n'.join(p for p in parts if p)


def validate_talk(plan):
    """Check presentation constraints before touching a template or output file."""
    pages = plan.get('slides')
    if not isinstance(pages, list) or not pages:
        raise ValueError('slides must be a nonempty list')
    if plan.get('required_slides') is not None and len(pages) != plan['required_slides']:
        raise ValueError('Slide count does not match required_slides.')
    if not plan.get('audience') or not plan.get('goal'):
        raise ValueError('State the audience and report goal.')
    if not isinstance(plan.get('duration_seconds'), int) or plan['duration_seconds'] <= 0:
        raise ValueError('duration_seconds must be a positive integer.')
    total = 0
    for number, page in enumerate(pages, 1):
        if not page.get('title') or not page.get('role'):
            raise ValueError(f'Page {number}: title and narrative role are required.')
        if not isinstance(page.get('seconds'), int) or page['seconds'] <= 0:
            raise ValueError(f'Page {number}: seconds must be positive.')
        if not page.get('notes') or not page.get('transition'):
            raise ValueError(f'Page {number}: spoken notes and transition are required.')
        if page.get('role') not in {'cover', 'agenda', 'question', 'background'} and not page.get('evidence'):
            raise ValueError(f'Page {number}: source locator is required.')
        if page.get('visual') and page['visual'].get('type') in {'bar', 'line', 'table'} and not page.get('evidence'):
            raise ValueError(f'Page {number}: data visual needs a source locator.')
        total += page['seconds']
    if total != plan['duration_seconds']:
        raise ValueError(f'Page seconds sum to {total}, expected {plan["duration_seconds"]}.')
    for item in plan.get('qa', []):
        if not item.get('question') or not item.get('answer') or not item.get('pages'):
            raise ValueError('Each Q&A item needs a question, answer and page references.')
        if any(not isinstance(p, int) or p < 1 or p > len(pages) for p in item['pages']):
            raise ValueError('Q&A refers to a nonexistent slide.')
    return {'slides': len(pages), 'speaking_seconds': total, 'qa_items': len(plan.get('qa', []))}


def build(plan_file, target, template=None):
    plan_file = Path(plan_file)
    plan = json.loads(plan_file.read_text(encoding='utf-8'))
    checks = validate_talk(plan)
    pages = plan['slides']
    if plan.get('required_slides') and len(pages) != plan['required_slides']:
        raise ValueError('Slide count does not match required_slides.')
    deck = Presentation(template) if template else Presentation()
    if template:
        clear_example_slides(deck)
    else:
        deck.slide_width = Inches(13.333)
        deck.slide_height = Inches(7.5)
    W, H = deck.slide_width / 914400, deck.slide_height / 914400
    report = {'plan_sha256': digest(plan_file), 'template_sha256': digest(template) if template else None,
              'plan_checks': checks, 'pages': []}
    for number, page in enumerate(pages, 1):
        slide = deck.slides.add_slide(choose_layout(deck, page))
        title = find_placeholder(slide, 'title')
        if title is None:
            title = slide.shapes.add_textbox(Inches(0.55), Inches(0.3), Inches(W - 1.1), Inches(0.75))
        write_text(title, page['title'], 26 if len(page['title']) < 48 else 22, True)
        visual = page.get('visual')
        body = page.get('body', [])
        if isinstance(body, list):
            body = '\n'.join(str(p) for p in body)
        if body:
            placeholder = find_placeholder(slide, 'subtitle' if page.get('role') in {'cover', 'title'} else 'body')
            if placeholder is None or placeholder == title:
                box = [0.65, 1.45, W * (0.42 if visual else 0.85), H - 2.0]
                placeholder = slide.shapes.add_textbox(*[Inches(v) for v in box])
            elif visual and placeholder.width / 914400 > W * 0.58:
                placeholder.width = Inches(W * 0.42)
            area = (placeholder.width / 914400) * (placeholder.height / 914400)
            size = max(15, min(22, int(16 + area / 7 - len(body) / 95)))
            write_text(placeholder, body, size)
        if visual:
            canvas = visual.get('box') or ([W * 0.50, 1.45, W * 0.43, H - 2.25] if body else [0.85, 1.35, W - 1.7, H - 2.1])
            add_visual(slide, visual, plan_file.parent, canvas)
            if visual.get('caption'):
                cap = slide.shapes.add_textbox(Inches(canvas[0]), Inches(canvas[1] + canvas[3] + 0.04), Inches(canvas[2]), Inches(0.35))
                write_text(cap, visual['caption'], 10)
        slide.notes_slide.notes_text_frame.text = make_notes(page)
        report['pages'].append({'page': number, 'role': page.get('role'), 'title': page['title'],
                                'layout': slide.slide_layout.name, 'evidence': page.get('evidence', []),
                                'seconds': page.get('seconds'), 'visual_type': visual.get('type') if visual else None})
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    deck.save(target)
    report['deck_sha256'] = digest(target)
    Path(str(target) + '.report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'built', 'slides': len(pages), 'output': str(target)}))


def revise(start, edits_file, target):
    deck = Presentation(start)
    actions = json.loads(Path(edits_file).read_text(encoding='utf-8'))
    changes = []
    for action in actions:
        page = action['page']
        slide = deck.slides[page - 1]
        kind = action['type']
        if kind == 'replace_text':
            matches = [shape for shape in slide.shapes if shape.has_text_frame and action['before'] in shape.text]
            if len(matches) != 1:
                raise ValueError(f'Page {page}: expected exactly one matching text shape, got {len(matches)}')
            shape = matches[0]
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.text = run.text.replace(action['before'], action['after'])
            if action['before'] in shape.text:
                raise ValueError('Text spans multiple runs; use a smaller exact selector or native editor.')
        elif kind == 'notes':
            frame = slide.notes_slide.notes_text_frame
            if action.get('before') and action['before'] not in frame.text:
                raise ValueError(f'Page {page}: notes selector missing')
            frame.text = frame.text.replace(action.get('before', ''), action['after']) if action.get('before') else action['after']
        elif kind == 'table_cell':
            tables = [shape.table for shape in slide.shapes if shape.has_table]
            if len(tables) != 1:
                raise ValueError(f'Page {page}: expected one table')
            cell = tables[0].cell(action['row'], action['column'])
            if cell.text != action['before']:
                raise ValueError(f'Page {page}: table cell does not match before text')
            cell.text = action['after']
        elif kind in {'add_table', 'add_bar'}:
            visual = {'type': 'table', 'rows': action['rows']} if kind == 'add_table' else {'type': 'bar', 'categories': action['categories'], 'series': action['series']}
            add_visual(slide, visual, Path(edits_file).parent, action.get('box', [7.0, 1.6, 5.0, 4.5]))
        else:
            raise ValueError('Unsupported edit type: ' + kind)
        changes.append({'page': page, 'type': kind, 'evidence': action.get('evidence')})
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    deck.save(target)
    report = {'start_sha256': digest(start), 'updated_sha256': digest(target), 'edits_sha256': digest(edits_file), 'changes': changes,
              'slide_count': len(deck.slides)}
    Path(str(target) + '.report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'revised', 'changes': len(changes), 'output': str(target)}))


def render(presentation, destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    presentation = Path(presentation).resolve()
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if soffice:
        profile = destination / '.lo-profile'
        command = [soffice, '-env:UserInstallation=' + profile.as_uri(), '--headless', '--convert-to', 'pdf',
                   '--outdir', str(destination), str(presentation)]
        subprocess.run(command, check=True, timeout=180)
    elif sys.platform == 'win32':
        script = ("$app=New-Object -ComObject PowerPoint.Application; "
                  "$deck=$app.Presentations.Open($env:SLIDE_SOURCE, $true, $false, $false); "
                  "try {$deck.SaveAs($env:SLIDE_PDF, 32)} finally {$deck.Close(); $app.Quit()}")
        env = dict(os.environ, SLIDE_SOURCE=str(presentation), SLIDE_PDF=str(destination / (presentation.stem + '.pdf')))
        subprocess.run(['powershell', '-NoProfile', '-Command', script], check=True, env=env, timeout=180)
    else:
        raise RuntimeError('No Office renderer found; install LibreOffice and mark preview incomplete.')
    pdf = destination / (presentation.stem + '.pdf')
    if not pdf.is_file():
        raise RuntimeError('Renderer did not create a PDF.')
    try:
        import fitz
        with fitz.open(pdf) as doc:
            if len(doc) != len(Presentation(presentation).slides):
                raise RuntimeError('PDF page count differs from PowerPoint slide count.')
            for number, page in enumerate(doc, 1):
                page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4), alpha=False).save(destination / f'slide-{number:02}.png')
    except ImportError:
        pass
    print(json.dumps({'status': 'rendered', 'pdf': str(pdf)}))


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_subparsers(dest='mode', required=True)
    for name in ('inspect', 'build', 'revise', 'render', 'validate'):
        cmd = modes.add_parser(name)
        cmd.add_argument('source')
        cmd.add_argument('target')
        if name == 'build':
            cmd.add_argument('--template')
        if name == 'revise':
            cmd.add_argument('output')
    args = parser.parse_args()
    if args.mode == 'inspect':
        inspect(args.source, args.target)
    elif args.mode == 'validate':
        report = validate_talk(json.loads(Path(args.source).read_text(encoding='utf-8')))
        Path(args.target).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(report))
    elif args.mode == 'build':
        build(args.source, args.target, args.template)
    elif args.mode == 'revise':
        revise(args.source, args.target, args.output)
    else:
        render(args.source, args.target)


if __name__ == '__main__':
    main()
