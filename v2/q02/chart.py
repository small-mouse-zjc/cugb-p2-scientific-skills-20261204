"""Plot verified table columns without estimating values from prose or images.

Usage: python chart.py spec.json output-dir
Requires matplotlib and openpyxl for XLSX input.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager

for family in ('Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei', 'WenQuanYi Zen Hei'):
    if any(font.name == family for font in font_manager.fontManager.ttflist):
        plt.rcParams['font.family'] = family
        break
plt.rcParams['axes.unicode_minus'] = False


def rows_from(path, sheet=None):
    if path.suffix.lower() == '.xlsx':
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('spec')
    parser.add_argument('output')
    args = parser.parse_args()
    spec_path = Path(args.spec)
    spec = json.loads(spec_path.read_text(encoding='utf-8'))
    source = (spec_path.parent / spec['source']).resolve()
    headings, raw = rows_from(source, spec.get('sheet'))
    for column in [spec['x'], spec['y'], spec.get('group'), spec.get('error')]:
        if column and column not in headings:
            raise ValueError('Missing source column: ' + column)
    for key in ('x_label', 'y_label', 'source_locator'):
        if not spec.get(key):
            raise ValueError('Missing required field: ' + key)
    groups = {}
    audit = []
    for row_no, row in enumerate(raw, 2):
        if any(str(row.get(k)) != str(v) for k, v in spec.get('where', {}).items()):
            continue
        item = {'x': row[spec['x']], 'y': number(row[spec['y']], row_no, spec['y']), 'row': row_no}
        if spec.get('error'):
            item['error'] = number(row[spec['error']], row_no, spec['error'])
            if item['error'] < 0:
                raise ValueError('Error magnitude cannot be negative.')
        key = str(row[spec['group']]) if spec.get('group') else 'Data'
        groups.setdefault(key, []).append(item)
        audit.append({'source_row': row_no, 'group': key, **item})
    if not audit:
        raise ValueError('No rows remain after filtering.')
    fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=180, layout='constrained')
    plt.rcParams['svg.fonttype'] = 'none'
    kind = spec.get('kind', 'scatter')
    palette = ['#126f76', '#bd5b3f', '#6b628f', '#8b741c', '#567e4e']
    labels = list(dict.fromkeys(str(item['x']) for item in audit))
    numeric_x = True
    try:
        [float(x) for x in labels]
    except ValueError:
        numeric_x = False
    for gi, (name, data) in enumerate(groups.items()):
        xs = [float(item['x']) if numeric_x else labels.index(str(item['x'])) for item in data]
        ys = [item['y'] for item in data]
        errors = [item.get('error', 0) for item in data] if spec.get('error') else None
        color = palette[gi % len(palette)]
        if kind == 'bar':
            n = len(groups)
            shift = (gi - (n - 1) / 2) * 0.76 / n
            ax.bar([x + shift for x in xs], ys, width=0.76 / n, label=name, color=color,
                   yerr=errors, capsize=3 if errors else 0)
        elif kind == 'line':
            ax.errorbar(xs, ys, yerr=errors, fmt='o-', color=color, capsize=3, label=name)
        elif kind == 'scatter':
            ax.errorbar(xs, ys, yerr=errors, fmt='o', color=color, capsize=3, label=name, markersize=7)
        else:
            raise ValueError('kind must be bar, line, or scatter.')
    if not numeric_x:
        ax.set_xticks(range(len(labels)), labels)
    ax.set_xlabel(spec['x_label'])
    ax.set_ylabel(spec['y_label'])
    if spec.get('title'):
        ax.set_title(spec['title'], loc='left')
    if len(groups) > 1:
        ax.legend(frameon=False)
    ax.spines[['top', 'right']].set_visible(False)
    ax.grid(axis='y', color='#dddddd', linewidth=0.7)
    destination = Path(args.output)
    destination.mkdir(parents=True, exist_ok=True)
    for suffix in ('svg', 'pdf', 'png'):
        fig.savefig(destination / ('chart.' + suffix), dpi=300)
    plt.close(fig)
    shutil.copy2(spec_path, destination / 'chart-spec.json') if spec_path.resolve() != (destination / 'chart-spec.json').resolve() else None
    report = {'source_file': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'source_locator': spec['source_locator'], 'columns': {k: spec.get(k) for k in ('x', 'y', 'group', 'error')},
              'rows': audit, 'uncertainty_meaning': spec.get('error_meaning'), 'kind': kind}
    (destination / 'chart-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'rendered', 'rows': len(audit), 'output': str(destination)}))


if __name__ == '__main__':
    main()
