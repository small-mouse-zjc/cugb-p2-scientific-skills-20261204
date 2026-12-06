"""Plot verified table columns without estimating values from prose or images.

Usage:
    python chart.py spec.json output-dir
    python chart.py --check output-dir

Supported kinds
    bar | line | scatter   grouped x/y with optional error bars
    box                    distribution of y per group (raw replicates)
    heatmap                matrix from x (column key), y (row key), value
    band                   x/y with lower/upper envelope (y_low, y_high)
    multi                  list of panel specs, each rendered into one figure

Every kind writes the same audit trail: source hash, source locator, column
mapping, per-row provenance, export parameters and file digests. Nothing is
digitised from a rendered image and nothing is invented.
"""
import argparse
import csv
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

CJK_FAMILIES = ('Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei',
                'SimHei', 'WenQuanYi Zen Hei', 'Noto Sans SC')
for _family in CJK_FAMILIES:
    if any(f.name == _family for f in font_manager.fontManager.ttflist):
        plt.rcParams['font.family'] = _family
        break
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['svg.fonttype'] = 'none'

PALETTE = ['#126f76', '#bd5b3f', '#6b628f', '#8b741c', '#567e4e',
           '#2f5d8a', '#a3442f', '#5f7d8c']
MIN_FONT_PT = 7.0


def rows_from(path, sheet=None):
    if path.suffix.lower() in ('.xlsx', '.xlsm'):
        from openpyxl import load_workbook
        book = load_workbook(path, read_only=True, data_only=True)
        table = book[sheet] if sheet else book.active
        iterator = table.iter_rows(values_only=True)
        headings = [str(v) if v is not None else '' for v in next(iterator)]
        rows = [dict(zip(headings, values)) for values in iterator]
    else:
        with path.open(encoding='utf-8-sig', newline='') as handle:
            sample = handle.read(2048)
            handle.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=',\t;')
            reader = csv.DictReader(handle, dialect=dialect)
            headings = reader.fieldnames or []
            rows = list(reader)
    if not headings or not rows:
        raise ValueError('Source table has no header or data rows.')
    return headings, rows


def number(value, row, column):
    try:
        return float(value)
    except (ValueError, TypeError):
        raise ValueError(f'Row {row}, column {column} is not a numeric value: {value!r}')


def pick(rows, spec):
    out = []
    for row_no, row in enumerate(rows, 2):
        if any(str(row.get(k)) != str(v) for k, v in (spec.get('where') or {}).items()):
            continue
        out.append((row_no, row))
    return out


def style_of(spec):
    style = spec.get('style') or {}
    return {
        'figsize': tuple(style.get('figsize') or (7.5, 4.8)),
        'dpi': int(style.get('dpi') or 300),
        'font_size': float(style.get('font_size') or 10),
        'title_size': float(style.get('title_size') or 12),
        'palette': style.get('palette') or PALETTE,
        'grid': bool(style.get('grid', True)),
        'legend': style.get('legend', 'auto'),
        'spine': bool(style.get('spine', False)),
    }


def apply_style(ax, spec, style):
    ax.set_xlabel(spec['x_label'], fontsize=style['font_size'])
    ax.set_ylabel(spec['y_label'], fontsize=style['font_size'])
    if spec.get('title'):
        ax.set_title(spec['title'], loc='left', fontsize=style['title_size'])
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontsize(style['font_size'] - 1)
    if style['grid']:
        ax.grid(axis='y', color='#dddddd', linewidth=0.7)
        ax.set_axisbelow(True)
    if not style['spine']:
        ax.spines[['top', 'right']].set_visible(False)


def draw_grouped(ax, spec, rows, style):
    kind = spec.get('kind', 'scatter')
    want = [c for c in (spec.get('x'), spec.get('y'), spec.get('group'), spec.get('error')) if c]
    claims = pick(rows, spec)
    groups, audit = {}, []
    for row_no, row in claims:
        item = {'x': row[spec['x']], 'y': number(row[spec['y']], row_no, spec['y']), 'source_row': row_no}
        if spec.get('error'):
            item['error'] = number(row[spec['error']], row_no, spec['error'])
            if item['error'] < 0:
                raise ValueError('Error magnitude cannot be negative.')
        key = str(row[spec['group']]) if spec.get('group') else 'Data'
        groups.setdefault(key, []).append(item)
        audit.append({'group': key, **item})
    if not audit:
        raise ValueError('No rows remain after filtering.')
    labels = list(dict.fromkeys(str(i['x']) for i in audit))
    try:
        [float(v) for v in labels]
        numeric_x = True
    except ValueError:
        numeric_x = False
    for gi, (name, data) in enumerate(groups.items()):
        xs = [float(i['x']) if numeric_x else labels.index(str(i['x'])) for i in data]
        ys = [i['y'] for i in data]
        errs = [i.get('error', 0) for i in data] if spec.get('error') else None
        color = style['palette'][gi % len(style['palette'])]
        if kind == 'bar':
            n = max(1, len(groups))
            shift = (gi - (n - 1) / 2) * 0.76 / n
            ax.bar([x + shift for x in xs], ys, width=0.76 / n, label=name, color=color,
                   yerr=errs, capsize=3 if errs else 0)
        elif kind == 'line':
            ax.errorbar(xs, ys, yerr=errs, fmt='o-', color=color, capsize=3, label=name)
        elif kind == 'scatter':
            ax.errorbar(xs, ys, yerr=errs, fmt='o', color=color, capsize=3, label=name, markersize=7)
        else:
            raise ValueError(f'Unsupported kind for grouped data: {kind}')
    if not numeric_x:
        ax.set_xticks(range(len(labels)), labels)
    if len(groups) > 1:
        ax.legend(frameon=False, fontsize=style['font_size'] - 1)
    return audit, want, 'grouped'


def draw_box(ax, spec, rows, style):
    claims = pick(rows, spec)
    groups, audit = {}, []
    for row_no, row in claims:
        key = str(row[spec['group']]) if spec.get('group') else 'Data'
        value = number(row[spec['y']], row_no, spec['y'])
        groups.setdefault(key, []).append(value)
        audit.append({'group': key, 'y': value, 'source_row': row_no})
    if not audit:
        raise ValueError('No rows remain after filtering.')
    names = list(groups)
    data = [groups[n] for n in names]
    bp = ax.boxplot(data, patch_artist=True, widths=0.55, medianprops={'color': '#1b1b1b'})
    for i, patch in enumerate(bp['boxes']):
        patch.set_facecolor(style['palette'][i % len(style['palette'])])
        patch.set_alpha(0.85)
    for i, values in enumerate(data):
        jitter = [((j % 5) - 2) * 0.045 for j in range(len(values))]
        ax.scatter([i + 1 + d for d in jitter], values, s=12, color='#2b2b2b', alpha=0.55, zorder=3)
    ax.set_xticks(range(1, len(names) + 1), names)
    return audit, [spec.get('group'), spec.get('y')], 'box'


def draw_heatmap(ax, spec, rows, style):
    claims = pick(rows, spec)
    xs, ys, cells, audit = [], [], {}, []
    for row_no, row in claims:
        cx, cy = str(row[spec['x']]), str(row[spec['y']])
        value = number(row[spec['value']], row_no, spec['value'])
        if cx not in xs:
            xs.append(cx)
        if cy not in ys:
            ys.append(cy)
        cells[(cy, cx)] = value
        audit.append({'x': cx, 'y': cy, 'value': value, 'source_row': row_no})
    if not audit:
        raise ValueError('No rows remain after filtering.')
    matrix = [[cells.get((cy, cx), float('nan')) for cx in xs] for cy in ys]
    image = ax.imshow(matrix, aspect='auto', cmap=spec.get('cmap', 'viridis'))
    ax.set_xticks(range(len(xs)), xs, rotation=45 if len(xs) > 6 else 0, ha='right' if len(xs) > 6 else 'center')
    ax.set_yticks(range(len(ys)), ys)
    bar = ax.figure.colorbar(image, ax=ax, shrink=0.85)
    bar.set_label(spec.get('value_label') or spec['value'], fontsize=style['font_size'] - 1)
    if spec.get('annotate', True):
        for iy, cy in enumerate(ys):
            for ix, cx in enumerate(xs):
                value = matrix[iy][ix]
                if value == value:
                    ax.text(ix, iy, f'{value:g}', ha='center', va='center',
                            fontsize=style['font_size'] - 2, color='#ffffff' if value < (max(
                                v for v in cells.values()) + min(v for v in cells.values())) / 2 else '#1b1b1b')
    return audit, [spec.get('x'), spec.get('y'), spec.get('value')], 'heatmap'


def draw_band(ax, spec, rows, style):
    claims = pick(rows, spec)
    points, audit = [], []
    for row_no, row in claims:
        item = {'x': number(row[spec['x']], row_no, spec['x']),
                'y': number(row[spec['y']], row_no, spec['y']),
                'low': number(row[spec['y_low']], row_no, spec['y_low']),
                'high': number(row[spec['y_high']], row_no, spec['y_high']),
                'source_row': row_no}
        if item['low'] > item['high']:
            raise ValueError(f'Row {row_no}: y_low exceeds y_high.')
        points.append(item)
        audit.append(item)
    if not audit:
        raise ValueError('No rows remain after filtering.')
    points.sort(key=lambda p: p['x'])
    xs = [p['x'] for p in points]
    color = style['palette'][0]
    ax.fill_between(xs, [p['low'] for p in points], [p['high'] for p in points],
                    color=color, alpha=0.18, linewidth=0, label=spec.get('band_label', 'Range'))
    ax.plot(xs, [p['y'] for p in points], color=color, linewidth=1.6,
            marker='o', markersize=4, label=spec.get('line_label', 'Central value'))
    ax.legend(frameon=False, fontsize=style['font_size'] - 1)
    return audit, [spec.get('x'), spec.get('y'), spec.get('y_low'), spec.get('y_high')], 'band'


DRAWERS = {'bar': draw_grouped, 'line': draw_grouped, 'scatter': draw_grouped,
           'box': draw_box, 'heatmap': draw_heatmap, 'band': draw_band}


def draw_panel(ax, spec, rows, style):
    kind = spec.get('kind', 'scatter')
    if kind not in DRAWERS:
        raise ValueError(f'kind must be one of {sorted(DRAWERS)}.')
    audit, columns, family = DRAWERS[kind](ax, spec, rows, style)
    apply_style(ax, spec, style)
    if spec.get('panel_label'):
        ax.text(-0.10, 1.06, spec['panel_label'], transform=ax.transAxes,
                fontsize=style['title_size'], fontweight='bold', va='bottom')
    return audit, columns, family


def render(spec, spec_dir, destination, stem='chart'):
    src = (spec_dir / spec['source']).resolve()
    if not src.exists():
        raise FileNotFoundError(f'Source table not found: {src}')
    headings, rows = rows_from(src, spec.get('sheet'))
    style = style_of(spec)
    plt.rcParams['font.size'] = style['font_size']

    panels = spec.get('panels')
    audit_payload = {'panels': []}
    if panels:
        ncols = int((spec.get('layout') or {}).get('cols') or min(2, len(panels)))
        nrows = (len(panels) + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=style['figsize'], dpi=style['dpi'],
                                 layout='constrained', squeeze=False)
        flat = [ax for row in axes for ax in row]
        for index, panel in enumerate(panels):
            merged = {**spec, **panel}
            merged.pop('panels', None)
            audit, columns, family = draw_panel(flat[index], merged, rows, style)
            audit_payload['panels'].append({'index': index + 1, 'kind': merged.get('kind'),
                                            'columns': columns, 'family': family, 'rows': audit})
        for extra in flat[len(panels):]:
            extra.set_visible(False)
    else:
        fig, ax = plt.subplots(figsize=style['figsize'], dpi=style['dpi'], layout='constrained')
        audit, columns, family = draw_panel(ax, spec, rows, style)
        audit_payload['panels'].append({'index': 1, 'kind': spec.get('kind', 'scatter'),
                                        'columns': columns, 'family': family, 'rows': audit})

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    produced = {}
    for suffix in ('svg', 'pdf', 'png'):
        path = destination / f'{stem}.{suffix}'
        fig.savefig(path, dpi=style['dpi'] if suffix == 'png' else None)
        produced[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    plt.close(fig)

    spec_copy = destination / 'chart-spec.json'
    if spec_copy.resolve() != Path(spec_dir / 'chart-spec.json').resolve():
        spec_copy.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding='utf-8')

    audit = {
        'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'source_file': str(src),
        'source_sha256': hashlib.sha256(src.read_bytes()).hexdigest(),
        'source_locator': spec.get('source_locator'),
        'source_headings': headings,
        'palette': style['palette'],
        'figsize_inch': list(style['figsize']),
        'png_dpi': style['dpi'],
        'svg_fonttype': 'none (text stays editable)',
        **audit_payload,
    }
    (destination / 'chart-audit.json').write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')

    manifest = {
        'artifacts': {k: {'sha256': v, 'bytes': (destination / k).stat().st_size} for k, v in produced.items()},
        'audit': 'chart-audit.json',
        'spec': 'chart-spec.json',
        'editable_text': True,
        'checks': {'svg_has_text_nodes': bool(_svg_has_text(destination / f'{stem}.svg'))},
    }
    (destination / 'chart-manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'status': 'rendered', 'panels': len(audit_payload['panels']),
            'output': str(destination), 'artifacts': produced}


def _svg_has_text(path):
    try:
        content = path.read_text(encoding='utf-8', errors='ignore')
        return '<text' in content
    except OSError:
        return False


def check(destination):
    destination = Path(destination)
    manifest_path = destination / 'chart-manifest.json'
    if not manifest_path.exists():
        raise SystemExit('No chart-manifest.json found; render the chart before checking.')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    problems, results = [], {}
    for name, meta in manifest['artifacts'].items():
        path = destination / name
        if not path.exists():
            problems.append(f'missing artifact: {name}')
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        ok = digest == meta['sha256']
        results[name] = {'sha256_match': ok, 'bytes': path.stat().st_size}
        if not ok:
            problems.append(f'hash mismatch: {name}')
    svg = destination / 'chart.svg'
    if svg.exists():
        results['svg_editable_text'] = _svg_has_text(svg)
        if not results['svg_editable_text']:
            problems.append('SVG has no text nodes (labels may be outlined)')
    audit_path = destination / 'chart-audit.json'
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding='utf-8'))
        rows = sum(len(panel['rows']) for panel in audit.get('panels', []))
        results['plotted_points'] = rows
        if rows == 0:
            problems.append('no plotted points recorded in audit')
    report = {'ok': not problems, 'problems': problems, 'files': results}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


def main():
    parser = argparse.ArgumentParser(description='Render publication charts from verified table columns.')
    parser.add_argument('spec', nargs='?', help='chart spec JSON, or output directory with --check')
    parser.add_argument('output', nargs='?', help='output directory')
    parser.add_argument('--check', action='store_true', help='verify an existing output directory')
    parser.add_argument('--stem', default='chart', help='output file stem')
    args = parser.parse_args()

    if args.check:
        target = args.spec or args.output
        if not target:
            parser.error('--check needs the output directory')
        sys.exit(check(target))

    if not args.spec or not args.output:
        parser.error('spec and output are required')

    spec_path = Path(args.spec)
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    for key in ('x_label', 'y_label', 'source_locator'):
        if not spec.get(key):
            raise ValueError('Missing required field: ' + key)
    result = render(spec, spec_path.parent, args.output, args.stem)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
