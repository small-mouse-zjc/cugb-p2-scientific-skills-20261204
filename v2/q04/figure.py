"""Render an evidence-linked, editable scientific figure.

Usage:
    python figure.py model.json output-dir
    python figure.py --check output-dir

The model is a small JSON graph: nodes (units, parts, stages, milestones) and
edges (connections, flows, sequence steps), each carrying a source locator.
Layout is derived from the graph, so the same model always reproduces the same
figure. Every node and edge is numbered and listed, which is what lets a reader
walk from a mark back to the material.

Supported model fields
    nodes[]        id, label, source (required); group, subtitle, order, shape
                   (rounded|square|diamond|pill), stage
    edges[]        from, to, kind, source (required); label, flow, dashed
    stages[]       label, from_rank, to_rank, color   (technology-route bands)
    orientation    "lr" (left→right default) or "tb" (top→bottom)
    title, subtitle
"""
import argparse
import hashlib
import json
import shutil
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle
import matplotlib.patheffects as pe

COLORS = ['#e6f1ee', '#edf1f6', '#f7eee1', '#eee9f4', '#f1f1e8', '#e9f3f7', '#f6ecec']
INK = '#263238'
EDGE = {'activation': '#25745c', 'inhibition': '#ad454b', 'transport': '#257ba3',
        'physical': '#555f6a', 'signal': '#8d5d23', 'dependency': '#586971',
        'sequence': '#586971', 'association': '#747b82', 'flow': '#1f6f8b',
        'feedback': '#8a4b8f', 'milestone': '#7a5c1e'}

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
    for stage in model.get('stages') or []:
        if 'label' not in stage or 'from_rank' not in stage or 'to_rank' not in stage:
            raise ValueError('Each stage needs label, from_rank and to_rank.')
    return {n['id']: n for n in nodes}


def wrap(label, width=22):
    return '\n'.join(textwrap.wrap(str(label), width=width, break_long_words=True,
                                   break_on_hyphens=False))


def box_color(group):
    if not group:
        return COLORS[0]
    return COLORS[int(hashlib.sha256(group.encode()).hexdigest()[:2], 16) % len(COLORS)]


def draw_node(ax, node, x, y, w, h, label_size):
    group = str(node.get('group', ''))
    shape = node.get('shape', 'rounded')
    color = box_color(group)
    if shape == 'diamond':
        cx, cy = x + w / 2, y + h / 2
        patch = Polygon([(cx, y - 0.12), (x + w + 0.12, cy), (cx, y + h + 0.12), (x - 0.12, cy)],
                        closed=True, facecolor=color, edgecolor='#7d8b91', linewidth=1.2, zorder=3)
        ax.add_patch(patch)
        text_y = cy
    else:
        style = 'round,pad=0.04,rounding_size=0.12' if shape != 'square' else 'square,pad=0.04'
        if shape == 'pill':
            style = 'round,pad=0.04,rounding_size=0.42'
        patch = FancyBboxPatch((x, y), w, h, boxstyle=style, facecolor=color,
                               edgecolor='#7d8b91', linewidth=1.2, zorder=3)
        ax.add_patch(patch)
        text_y = y + h / 2 + (0.10 if node.get('subtitle') else 0)
    ax.text(x + w / 2, text_y, wrap(node['label']),
            ha='center', va='center', fontsize=label_size, color=INK, zorder=4)
    if node.get('subtitle'):
        ax.text(x + w / 2, y + h / 2 - 0.20, str(node['subtitle']), ha='center', va='center',
                fontsize=max(7, label_size - 4), color='#4f5b62', zorder=4)
    if group:
        ax.text(x + w / 2, y - 0.10, group, ha='center', va='top', fontsize=8,
                color='#57636a', zorder=4)


def edge_anchors(a, b, w, h, orientation):
    ax_, ay = a
    bx_, by = b
    if orientation == 'lr':
        if bx_ > ax_ + 1e-6:
            return (ax_ + w, ay + h / 2), (bx_, by + h / 2)
        if bx_ < ax_ - 1e-6:
            return (ax_, ay + h / 2), (bx_ + w, by + h / 2)
    else:
        if by > ay + 1e-6:
            return (ax_ + w / 2, ay), (bx_ + w / 2, by + h)
        if by < ay - 1e-6:
            return (ax_ + w / 2, ay + h), (bx_ + w / 2, by)
    # same cell: offset sideways so two arrows do not sit on each other
    return (ax_ + w / 2, ay + (h if by > ay else 0)), (bx_ + w / 2, by + (0 if by > ay else h))


def draw(model, destination):
    nodes = validate(model)
    edges = model.get('edges', [])
    stages = model.get('stages') or []
    orientation = model.get('orientation', 'lr')
    ranks = layers(nodes, edges)
    buckets = {}
    for key, rank in ranks.items():
        buckets.setdefault(rank, []).append(key)
    for rank, items in buckets.items():
        items.sort(key=lambda key: (str(nodes[key].get('stage', '')),
                                    str(nodes[key].get('group', '')),
                                    str(nodes[key].get('order', '')), key))

    n_ranks = max(buckets) + 1
    widest = max(len(items) for items in buckets.values())
    box_w, box_h = 2.35, 0.90
    gap_x, gap_y = 3.4, 1.55
    if orientation == 'lr':
        width = max(10, n_ranks * gap_x + 1.6)
        height = max(4.2, widest * gap_y + 2.6 + (0.7 if stages else 0))
    else:
        width = max(9, widest * 3.0 + 1.6)
        height = max(4.5, n_ranks * 2.0 + 2.6 + (0.7 if stages else 0))

    fig, ax = plt.subplots(figsize=(width, height), dpi=180)
    fig.patch.set_facecolor('#ffffff')
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis('off')
    positions = {}

    top_band = 0.75 if stages else 0.0
    if stages:
        palette = ['#eef4f1', '#eef1f6', '#f7f1e8', '#f2eef6', '#f0f3ea']
        for i, stage in enumerate(sorted(stages, key=lambda s: s['from_rank'])):
            r0, r1 = int(stage['from_rank']), int(stage['to_rank'])
            if orientation == 'lr':
                x0 = 0.55 + r0 * gap_x - 0.45
                x1 = 0.55 + r1 * gap_x + box_w + 0.45
                band = Rectangle((x0, 0.55), x1 - x0, height - 1.35, facecolor=stage.get('color') or palette[i % len(palette)],
                                 edgecolor='#c9d3d6', linewidth=0.8, zorder=0)
                ax.add_patch(band)
                ax.text((x0 + x1) / 2, height - 0.62, str(stage['label']), ha='center', va='center',
                        fontsize=10, color='#3c4a51', weight='bold', zorder=1)
            else:
                y0 = height - 0.55 - r1 * 2.0 - box_h - 0.35
                y1 = height - 0.55 - r0 * 2.0 + 0.35
                band = Rectangle((0.55, y0), width - 1.1, y1 - y0, facecolor=stage.get('color') or palette[i % len(palette)],
                                 edgecolor='#c9d3d6', linewidth=0.8, zorder=0)
                ax.add_patch(band)
                ax.text(0.70, (y0 + y1) / 2, str(stage['label']), ha='left', va='center',
                        fontsize=10, color='#3c4a51', weight='bold', rotation=90, zorder=1)

    for rank, items in buckets.items():
        for row, key in enumerate(items):
            if orientation == 'lr':
                x = 0.80 + rank * gap_x
                y = height - 1.85 - top_band - row * gap_y
            else:
                x = 0.90 + row * 3.0
                y = height - 1.60 - top_band - rank * 2.0
            positions[key] = (x, y)
            label = str(nodes[key]['label'])
            draw_node(ax, nodes[key], x, y, box_w, box_h, 12 if len(label) < 38 else 10)

    for number, edge in enumerate(edges, 1):
        a, b = positions[edge['from']], positions[edge['to']]
        kind = edge['kind']
        color = EDGE.get(kind, '#555f6a')
        start, end = edge_anchors(a, b, box_w, box_h, orientation)
        same_cell = abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6
        curve = 0 if abs(b[1] - a[1]) < 0.3 and orientation == 'lr' else 0.13 * (1 if number % 2 else -1)
        if same_cell:
            curve = 0.45
        style = '-[' if kind == 'inhibition' else '-' if kind in {'association', 'physical'} else '-|>'
        dashed = edge.get('dashed') or kind in {'association', 'hypothesis'}
        arrow = FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=15, linewidth=1.6,
                                color=color, connectionstyle=f'arc3,rad={curve}', zorder=2,
                                linestyle='--' if dashed else '-')
        ax.add_patch(arrow)
        mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        tag = str(number)
        if edge.get('flow') not in (None, ''):
            tag = f"{number} · {edge['flow']}"
        elif edge.get('label'):
            tag = f"{number} · {edge['label']}"
        ax.text(mid[0], mid[1] + 0.13, tag, color=color, ha='center', va='bottom', fontsize=8,
                bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 0.3, 'alpha': 0.85}, zorder=5)

    title = model.get('title', 'Scientific figure')
    ax.text(0.70, height - 0.28, title, fontsize=17, weight='bold', color=INK, va='top')
    if model.get('subtitle'):
        ax.text(0.70, height - 0.70, str(model['subtitle']), fontsize=10.5, color='#55636b', va='top')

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
        ax.text(0.70, 0.30, wrap(legend, max(72, int(width * 11))), fontsize=8.5,
                color='#525c61', va='bottom')
    if stages:
        ax.text(0.70, 0.12, 'Bands = stages; diamonds = milestones; numbered arrows = relations in the table.',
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
            'orientation': orientation, 'positions': positions, 'legend': legend,
            'artifacts': artifacts}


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
                'editable_text': True}
    (destination / 'figure-manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'rendered', 'output': str(destination),
                      'nodes': report['nodes'], 'edges': report['edges'],
                      'stages': report['stages']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
