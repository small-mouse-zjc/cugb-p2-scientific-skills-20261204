"""Render an evidence-linked, editable scientific figure.

Usage:
    python figure.py model.json output-dir
    python figure.py --check output-dir

The model is a small JSON graph: nodes (units, parts, stages, milestones) and
edges (connections, flows, sequence steps), each carrying a source locator.
Layout comes from the graph plus an explicit `layout` choice, so the same model
always reproduces the same figure.

Layouts
    layered   left-to-right (default) or top-to-bottom dependency route
    quad      four quadrant panels — one per stage — for graphical abstracts
    lanes     one horizontal lane per group — for apparatus and process flows

Supported model fields
    nodes[]        id, label, source (required); group, subtitle, order, shape
                   (rounded|square|diamond|pill), stage
    edges[]        from, to, kind, source (required); label, flow, dashed
    stages[]       label, from_rank, to_rank (rank used by layered only)
    layout         "layered" | "quad" | "lanes"
    orientation    "lr" | "tb"  (layered only)
    title, subtitle
"""
import argparse
import hashlib
import json
import math
import shutil
import textwrap
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

COLORS = ['#e6f1ee', '#edf1f6', '#f7eee1', '#eee9f4', '#f1f1e8', '#e9f3f7', '#f6ecec']
INK = '#263238'
EDGE = {'activation': '#25745c', 'inhibition': '#ad454b', 'transport': '#257ba3',
        'physical': '#555f6a', 'signal': '#8d5d23', 'dependency': '#586971',
        'sequence': '#586971', 'association': '#747b82', 'flow': '#1f6f8b',
        'feedback': '#8a4b8f', 'milestone': '#7a5c1e'}

HEADER = 1.34      # title + subtitle band, in data units
FOOTER = 1.20      # legend + note band
BOX_W, BOX_H = 2.35, 0.86

for family in ('Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei',
               'WenQuanYi Zen Hei', 'Noto Sans SC'):
    if any(f.name == family for f in font_manager.fontManager.ttflist):
        plt.rcParams['font.family'] = family
        break
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['svg.fonttype'] = 'none'


def layers(nodes, edges):
    """Rank nodes by supported directions; collapse cycles into one layer."""
    ids = list(nodes)
    adj = {i: [] for i in ids}
    for edge in edges:
        adj[edge['from']].append(edge['to'])
    index, stack, on_stack, indices, low, components = 0, [], set(), {}, {}, []

    def visit(v):
        nonlocal index
        indices[v] = low[v] = index
        index += 1
        stack.append(v)
        on_stack.add(v)
        for w in adj[v]:
            if w not in indices:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], indices[w])
        if low[v] == indices[v]:
            component = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                component.append(w)
                if w == v:
                    break
            components.append(component)

    for node in ids:
        if node not in indices:
            visit(node)
    owner = {node: c for c, members in enumerate(components) for node in members}
    deps = {c: set() for c in range(len(components))}
    for edge in edges:
        a, b = owner[edge['from']], owner[edge['to']]
        if a != b:
            deps[b].add(a)
    depth = {}

    def rank(c):
        if c not in depth:
            depth[c] = 0 if not deps[c] else 1 + max(rank(p) for p in deps[c])
        return depth[c]

    for c in deps:
        rank(c)
    return {node: depth[owner[node]] for node in ids}


def validate(model):
    nodes = model.get('nodes', [])
    edges = model.get('edges', [])
    if not nodes or len(nodes) > 36:
        raise ValueError('Provide 1 to 36 source-backed nodes; split larger figures into panels.')
    ids = [n.get('id') for n in nodes]
    if len(set(ids)) != len(ids) or any(not i for i in ids):
        raise ValueError('Each node needs a unique nonempty id.')
    for node in nodes:
        if not node.get('label') or not node.get('source'):
            raise ValueError('Every node needs a label and a source locator: ' + str(node.get('id')))
    for edge in edges:
        if edge.get('from') not in ids or edge.get('to') not in ids:
            raise ValueError('An edge refers to an unknown node.')
        if not edge.get('source') or not edge.get('kind'):
            raise ValueError('Every edge needs a relation kind and source locator.')
    layout = model.get('layout', 'layered')
    if layout not in ('layered', 'quad', 'lanes'):
        raise ValueError('layout must be layered, quad or lanes.')
    for stage in model.get('stages') or []:
        if 'label' not in stage:
            raise ValueError('Each stage needs a label.')
        if layout == 'layered' and ('from_rank' not in stage or 'to_rank' not in stage):
            raise ValueError('Layered stages need from_rank and to_rank.')
    return {n['id']: n for n in nodes}


def wrap(label, width=22):
    return '\n'.join(textwrap.wrap(str(label), width=width, break_long_words=True,
                                   break_on_hyphens=False))


def box_color(group):
    if not group:
        return COLORS[0]
    return COLORS[int(hashlib.sha256(group.encode()).hexdigest()[:2], 16) % len(COLORS)]


def place_grid(count, rect, box_w, box_h, gap=0.42, cols=None):
    """Lower-left corners for `count` boxes, gridded and centred inside rect."""
    if count == 0:
        return []
    x0, y0, x1, y1 = rect
    if cols is None:
        cols = max(1, math.ceil(math.sqrt(count)))
    cols = max(1, min(cols, count))
    rows = math.ceil(count / cols)
    if rows == 1:
        cols = count
    step_x = box_w + gap
    step_y = box_h + gap
    if cols > 1 and (cols - 1) * step_x + box_w > (x1 - x0):
        step_x = ((x1 - x0) - box_w) / (cols - 1)
    if rows > 1 and (rows - 1) * step_y + box_h > (y1 - y0):
        step_y = ((y1 - y0) - box_h) / (rows - 1)
    span_x = (cols - 1) * step_x + box_w
    span_y = (rows - 1) * step_y + box_h
    left = (x0 + x1) / 2 - span_x / 2
    top = (y0 + y1) / 2 + span_y / 2
    return [(left + c * step_x, top - r * step_y - box_h)
            for r in range(rows) for c in range(cols)][:count]


def draw_node(ax, node, x, y, w, h, label_size, show_group=True):
    group = str(node.get('group', ''))
    shape = node.get('shape', 'rounded')
    color = box_color(group)
    if shape == 'diamond':
        cx, cy = x + w / 2, y + h / 2
        ax.add_patch(Polygon([(cx, y - 0.16), (x + w + 0.20, cy), (cx, y + h + 0.16),
                              (x - 0.20, cy)], closed=True, facecolor=color,
                             edgecolor='#7d8b91', linewidth=1.2, zorder=3))
        text_y = cy
    else:
        style = 'square,pad=0.04' if shape == 'square' else (
            'round,pad=0.04,rounding_size=0.40' if shape == 'pill' else
            'round,pad=0.04,rounding_size=0.10')
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=style, facecolor=color,
                                    edgecolor='#7d8b91', linewidth=1.2, zorder=3))
        text_y = y + h / 2 + (0.10 if node.get('subtitle') else 0)
    ax.text(x + w / 2, text_y, wrap(node['label']), ha='center', va='center',
            fontsize=label_size, color=INK, zorder=4)
    if node.get('subtitle'):
        ax.text(x + w / 2, y + h / 2 - 0.20, str(node['subtitle']), ha='center', va='center',
                fontsize=max(7.5, label_size - 4), color='#4f5b62', zorder=4)
    if group and show_group:
        ax.text(x + w / 2, y - 0.08, group, ha='center', va='top', fontsize=8,
                color='#57636a', zorder=4)


def anchors(a, b, orientation):
    ax_, ay = a[0] + BOX_W / 2, a[1] + BOX_H / 2
    bx_, by = b[0] + BOX_W / 2, b[1] + BOX_H / 2
    if orientation == 'lr':
        if bx_ >= ax_:
            return (a[0] + BOX_W, ay), (b[0], by)
        return (a[0], ay), (b[0] + BOX_W, by)
    if by <= ay:
        return (ax_, a[1]), (bx_, b[1] + BOX_H)
    return (ax_, a[1] + BOX_H), (bx_, b[1])


def stage_buckets(nodes, ranks, stages):
    """Assign each node to one of at most four stage cells."""
    ids = list(nodes)
    if stages:
        buckets = OrderedDict((i, []) for i in range(min(4, len(stages))))
        ceiling = max(ranks.values()) + 1
        for node_id in ids:
            label = str(nodes[node_id].get('stage', ''))
            target = None
            for index, stage in enumerate(stages[:4]):
                if label and label in (str(stage['label']), str(index + 1)):
                    target = index
                    break
            if target is None:
                target = min(len(buckets) - 1, ranks[node_id] * len(buckets) // ceiling)
            buckets[target].append(node_id)
        return buckets
    buckets = OrderedDict()
    for node_id in ids:
        buckets.setdefault(min(3, ranks[node_id]), []).append(node_id)
    return buckets


def lane_buckets(nodes, ranks):
    lanes = OrderedDict()
    for node_id in sorted(nodes, key=lambda k: (ranks[k], str(nodes[k].get('order', '')))):
        lanes.setdefault(str(nodes[node_id].get('group') or 'Main stream'), []).append(node_id)
    return lanes


def draw(model, destination):
    nodes = validate(model)
    edges = model.get('edges', [])
    stages = model.get('stages') or []
    layout = model.get('layout', 'layered')
    orientation = model.get('orientation', 'lr')
    ranks = layers(nodes, edges)

    buckets = OrderedDict()
    for key, rank in ranks.items():
        buckets.setdefault(rank, []).append(key)
    for rank, items in buckets.items():
        items.sort(key=lambda key: (str(nodes[key].get('stage', '')),
                                    str(nodes[key].get('group', '')),
                                    str(nodes[key].get('order', '')), key))

    positions, panels, band_titles = {}, [], []
    palette = ['#eef4f1', '#eef1f6', '#f7f1e8', '#f2eef6', '#f0f3ea']
    show_group = True

    if layout == 'quad':
        width, height = 11.5, 8.4
        groups = stage_buckets(nodes, ranks, stages)
        x0, x1 = 0.60, width - 0.60
        y0, y1 = FOOTER + 0.15, height - HEADER
        gap = 0.38
        panel_w = (x1 - x0 - gap) / 2
        panel_h = (y1 - y0 - gap) / 2
        rects = [(x0, y1 - panel_h, x0 + panel_w, y1),
                 (x0 + panel_w + gap, y1 - panel_h, x1, y1),
                 (x0, y0, x0 + panel_w, y0 + panel_h),
                 (x0 + panel_w + gap, y0, x1, y0 + panel_h)]
        show_group = False
        for index, items in enumerate(groups.values()):
            if index >= len(rects):
                break
            px0, py0, px1, py1 = rects[index]
            panels.append((px0, py0, px1, py1, palette[index % len(palette)]))
            title = stages[index]['label'] if index < len(stages) else f'Panel {chr(65 + index)}'
            band_titles.append((px0 + 0.16, py1 - 0.12, f'{chr(97 + index)}  {title}'))
            inner = (px0 + 0.22, py0 + 0.16, px1 - 0.22, py1 - 0.52)
            for node_id, spot in zip(items, place_grid(len(items), inner, BOX_W, BOX_H, 0.40)):
                positions[node_id] = spot

    elif layout == 'lanes':
        lanes = lane_buckets(nodes, ranks)
        widest = max(len(v) for v in lanes.values())
        label_w = 1.05
        width = label_w + 1.45 + widest * (BOX_W + 0.78) + 0.45
        lane_h = BOX_H + 0.80
        height = HEADER + len(lanes) * lane_h + FOOTER
        show_group = False
        for index, (name, items) in enumerate(lanes.items()):
            top = height - HEADER - index * lane_h
            bottom = top - lane_h
            panels.append((0.50, bottom + 0.10, width - 0.50, top - 0.10,
                           palette[index % len(palette)] if index % 2 else '#fbfcfc'))
            band_titles.append((0.62, (top + bottom) / 2, name))
            inner = (label_w + 1.35, bottom + 0.28, width - 0.55, top - 0.28)
            for node_id, spot in zip(items, place_grid(len(items), inner, BOX_W, BOX_H, 0.78,
                                                      cols=len(items))):
                positions[node_id] = spot

    else:
        rank_rows = max(len(v) for v in buckets.values())
        gap_x, gap_y = BOX_W + 1.10, BOX_H + 0.62
        top_extra = 0.62 if stages else 0.0
        content_top = height_top = 0.0
        if orientation == 'lr':
            width = 1.45 + (max(buckets) + 1) * gap_x
            height = HEADER + top_extra + rank_rows * gap_y + FOOTER - 0.10
        else:
            width = 1.60 + rank_rows * (BOX_W + 1.25)
            height = HEADER + top_extra + (max(buckets) + 1) * (BOX_H + 0.95) + FOOTER
        content_top = height - HEADER - top_extra
        content_bottom = FOOTER - 0.05
        if stages:
            for i, stage in enumerate(sorted(stages, key=lambda s: s['from_rank'])):
                r0, r1 = int(stage['from_rank']), int(stage['to_rank'])
                if orientation == 'lr':
                    sx0 = 0.62 + r0 * gap_x - 0.42
                    sx1 = 0.62 + r1 * gap_x + BOX_W + 0.42
                    panels.append((sx0, content_bottom, sx1, content_top,
                                   stage.get('color') or palette[i % len(palette)]))
                    band_titles.append(((sx0 + sx1) / 2, content_top - 0.10, str(stage['label'])))
                else:
                    sy1 = content_top + 0.30 - r0 * (BOX_H + 0.95)
                    sy0 = content_top + 0.30 - r1 * (BOX_H + 0.95) - BOX_H - 0.30
                    panels.append((0.55, sy0, width - 0.55, sy1,
                                   stage.get('color') or palette[i % len(palette)]))
                    band_titles.append((0.68, (sy0 + sy1) / 2, str(stage['label'])))
        if orientation == 'lr':
            for rank, items in buckets.items():
                inner = (0.62 + rank * gap_x - 0.22, content_bottom + 0.22,
                         0.62 + rank * gap_x + BOX_W + 0.22, content_top - 0.16)
                for node_id, spot in zip(items, place_grid(len(items), inner, BOX_W, BOX_H,
                                                          gap_y - BOX_H, cols=1)):
                    positions[node_id] = spot
        else:
            for rank, items in buckets.items():
                top = content_top + 0.30 - rank * (BOX_H + 0.95)
                inner = (0.75, top - BOX_H - 0.30, width - 0.75, top + 0.10)
                for node_id, spot in zip(items, place_grid(len(items), inner, BOX_W, BOX_H, 0.62,
                                                          cols=len(items))):
                    positions[node_id] = spot

    fig, ax = plt.subplots(figsize=(width, height), dpi=180)
    fig.patch.set_facecolor('#ffffff')
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis('off')

    for px0, py0, px1, py1, color in panels:
        ax.add_patch(Rectangle((px0, py0), px1 - px0, py1 - py0, facecolor=color,
                               edgecolor='#cfd8db', linewidth=0.9, zorder=0))
    for bx, by, text in band_titles:
        rotation = 90 if (layout == 'layered' and orientation == 'tb' and stages) else 0
        ha = 'center' if rotation == 0 else 'left'
        va = 'top' if (rotation == 0 and layout != 'lanes') else 'center'
        ax.text(bx, by, text, fontsize=11 if layout != 'lanes' else 10.5, weight='bold',
                color='#3a484f', ha=ha, va=va, rotation=rotation, zorder=1)

    for key, (x, y) in positions.items():
        label = str(nodes[key]['label'])
        draw_node(ax, nodes[key], x, y, BOX_W, BOX_H, 12 if len(label) < 40 else 10.5,
                  show_group=show_group)

    for number, edge in enumerate(edges, 1):
        a, b = positions[edge['from']], positions[edge['to']]
        kind = edge['kind']
        color = EDGE.get(kind, '#555f6a')
        orient = orientation if layout == 'layered' else 'lr'
        start, end = anchors(a, b, orient)
        spread = abs(b[1] - a[1])
        curve = 0 if (spread < 0.25 and orient == 'lr') else 0.11 * (1 if number % 2 else -1)
        if abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6:
            curve = 0.42
        style = '-[' if kind == 'inhibition' else '-' if kind in {'association', 'physical'} else '-|>'
        dashed = edge.get('dashed') or kind in {'association', 'hypothesis'}
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=14, linewidth=1.5,
                                     color=color, connectionstyle=f'arc3,rad={curve}', zorder=2,
                                     linestyle='--' if dashed else '-',
                                     shrinkA=1.5, shrinkB=1.5))
        tag = str(number)
        if edge.get('flow') not in (None, ''):
            tag = f"{number} · {edge['flow']}"
        elif edge.get('label'):
            tag = f"{number} · {edge['label']}"
        lx = 0.52 * start[0] + 0.48 * end[0]
        ly = 0.52 * start[1] + 0.48 * end[1] + (0.02 * spread if curve else 0.0)
        ax.text(lx, ly + 0.16, tag, color=color, ha='center', va='bottom', fontsize=8.2,
                bbox={'facecolor': 'white', 'edgecolor': color, 'linewidth': 0.4,
                      'boxstyle': 'round,pad=0.22', 'alpha': 0.96}, zorder=5)

    ax.text(0.52, height - 0.10, model.get('title', 'Scientific figure'), fontsize=17.5,
            weight='bold', color=INK, va='top')
    if model.get('subtitle'):
        ax.text(0.52, height - 0.56, str(model['subtitle']), fontsize=10.5,
                color='#55636b', va='top')

    legend_parts = []
    for i, edge in enumerate(edges, 1):
        text = f"{i}. {edge['kind']}"
        if edge.get('label'):
            text += f" ({edge['label']})"
        if edge.get('flow') not in (None, ''):
            text += f" [{edge['flow']}]"
        legend_parts.append(text)
    legend = '; '.join(legend_parts)
    if legend:
        ax.text(0.52, 0.62, wrap(legend, max(78, int(width * 12))), fontsize=8.6,
                color='#525c61', va='top')
    ax.text(0.52, 0.18, wrap('Panels group one stage or one stream; diamonds mark decisions; '
                             'numbered arrows are the relations listed above.', 120),
            fontsize=8, color='#6b777d', va='bottom')

    destination.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    for suffix in ('svg', 'pdf', 'png'):
        path = destination / f'figure.{suffix}'
        kwargs = {'bbox_inches': 'tight', 'pad_inches': 0.12}
        if suffix == 'png':
            kwargs['dpi'] = 240
        fig.savefig(path, format=suffix, **kwargs)
        artifacts[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    plt.close(fig)
    return {'nodes': len(nodes), 'edges': len(edges), 'stages': len(stages),
            'layout': layout, 'orientation': orientation, 'positions': positions,
            'legend': legend, 'artifacts': artifacts}


def check(destination):
    destination = Path(destination)
    manifest_path = destination / 'figure-manifest.json'
    if not manifest_path.exists():
        raise SystemExit('No figure-manifest.json; render the figure first.')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    problems, files = [], {}
    for name, meta in manifest['artifacts'].items():
        path = destination / name
        if not path.exists():
            problems.append(f'missing artifact: {name}')
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        files[name] = {'sha256_match': digest == meta['sha256'], 'bytes': path.stat().st_size}
        if digest != meta['sha256']:
            problems.append(f'hash mismatch: {name}')
    audit_path = destination / 'figure-audit.json'
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding='utf-8'))
        missing = [nid for nid, loc in (audit.get('source_locators') or {}).items() if not loc]
        if missing:
            problems.append('nodes without source locator: ' + ', '.join(missing))
        files['nodes'] = audit.get('nodes')
        files['edges'] = audit.get('edges')
        files['layout'] = audit.get('layout')
    svg = destination / 'figure.svg'
    if svg.exists():
        editable = '<text' in svg.read_text(encoding='utf-8', errors='ignore')
        files['svg_editable_text'] = editable
        if not editable:
            problems.append('SVG has no text nodes (labels may be outlined)')
    report = {'ok': not problems, 'problems': problems, 'files': files}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not problems else 1


def main():
    parser = argparse.ArgumentParser(description='Render an evidence-linked relation figure.')
    parser.add_argument('model', nargs='?')
    parser.add_argument('output', nargs='?')
    parser.add_argument('--check', action='store_true', help='verify an existing output directory')
    args = parser.parse_args()

    if args.check:
        target = args.model or args.output
        if not target:
            parser.error('--check needs the output directory')
        raise SystemExit(check(target))

    if not args.model or not args.output:
        parser.error('model and output are required')

    source = Path(args.model)
    model = json.loads(source.read_text(encoding='utf-8'))
    destination = Path(args.output)
    report = draw(model, destination)
    target = destination / 'figure-model.json'
    if source.resolve() != target.resolve():
        shutil.copy2(source, target)
    report['model_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    report['generated_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    report['source_locators'] = {n['id']: n['source'] for n in model['nodes']}
    report['edge_sources'] = [{'n': i, 'kind': e['kind'], 'source': e['source']}
                              for i, e in enumerate(model.get('edges', []), 1)]
    (destination / 'figure-audit.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    manifest = {'artifacts': {k: {'sha256': v, 'bytes': (destination / k).stat().st_size}
                              for k, v in report['artifacts'].items()},
                'audit': 'figure-audit.json', 'model': 'figure-model.json',
                'layout': report['layout'], 'editable_text': True}
    (destination / 'figure-manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'rendered', 'output': str(destination),
                      'nodes': report['nodes'], 'edges': report['edges'],
                      'stages': report['stages'], 'layout': report['layout']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
