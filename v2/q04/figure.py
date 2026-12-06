"""Render an evidence-linked, editable scientific relation drawing.

Usage: python figure.py model.json output-dir
Requires matplotlib. The JSON model is retained alongside SVG, PDF and PNG.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


COLORS = ['#e6f1ee', '#edf1f6', '#f7eee1', '#eee9f4', '#f1f1e8']
INK = '#263238'
EDGE = {'activation': '#25745c', 'inhibition': '#ad454b', 'transport': '#257ba3',
        'physical': '#555f6a', 'signal': '#8d5d23', 'dependency': '#586971',
        'sequence': '#586971', 'association': '#747b82'}

for family in ('Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei', 'WenQuanYi Zen Hei'):
    if any(font.name == family for font in font_manager.fontManager.ttflist):
        plt.rcParams['font.family'] = family
        break
plt.rcParams['axes.unicode_minus'] = False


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
    result = {}
    for node in ids:
        result[node] = depth[owner[node]]
    return result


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
    return {n['id']: n for n in nodes}


def wrap(label, width=22):
    return '\n'.join(textwrap.wrap(str(label), width=width, break_long_words=True, break_on_hyphens=False))


def draw(model, destination):
    nodes = validate(model)
    edges = model.get('edges', [])
    ranks = layers(nodes, edges)
    buckets = {}
    for key, rank in ranks.items():
        buckets.setdefault(rank, []).append(key)
    for rank, items in buckets.items():
        items.sort(key=lambda key: (str(nodes[key].get('group', '')), str(nodes[key].get('order', '')), key))
    width = max(10, (max(buckets) + 1) * 3.4 + 1.6)
    height = max(4.2, max(len(items) for items in buckets.values()) * 1.55 + 2.3)
    fig, ax = plt.subplots(figsize=(width, height), dpi=180)
    fig.patch.set_facecolor('#ffffff')
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis('off')
    plt.rcParams['svg.fonttype'] = 'none'
    positions = {}
    box_w, box_h = 2.35, 0.90
    for rank, items in buckets.items():
        for row, key in enumerate(items):
            x = 0.80 + rank * 3.4
            y = height - 1.85 - row * 1.55
            positions[key] = (x, y)
            group = str(nodes[key].get('group', ''))
            color = COLORS[int(hashlib.sha256(group.encode()).hexdigest()[:2], 16) % len(COLORS)] if group else COLORS[0]
            shape = nodes[key].get('shape', 'rounded')
            box = FancyBboxPatch((x, y), box_w, box_h, boxstyle='round,pad=0.04,rounding_size=0.12' if shape != 'square' else 'square,pad=0.04',
                                 facecolor=color, edgecolor='#7d8b91', linewidth=1.2, zorder=3)
            ax.add_patch(box)
            ax.text(x + box_w / 2, y + box_h / 2, wrap(nodes[key]['label']), ha='center', va='center',
                    fontsize=12 if len(str(nodes[key]['label'])) < 38 else 10, color=INK, zorder=4)
            if group:
                ax.text(x + box_w / 2, y - 0.12, group, ha='center', va='top', fontsize=8, color='#57636a')
    for number, edge in enumerate(edges, 1):
        a, b = positions[edge['from']], positions[edge['to']]
        kind = edge['kind']
        color = EDGE.get(kind, '#555f6a')
        if b[0] > a[0]:
            start = (a[0] + box_w, a[1] + box_h / 2)
            end = (b[0], b[1] + box_h / 2)
        elif b[0] < a[0]:
            start = (a[0], a[1] + box_h / 2)
            end = (b[0] + box_w, b[1] + box_h / 2)
        else:
            offset = 0.12 * ((number % 4) - 1.5)
            start = (a[0] + box_w / 2 + offset, a[1] + (box_h if b[1] > a[1] else 0))
            end = (b[0] + box_w / 2 + offset, b[1] + (0 if b[1] > a[1] else box_h))
        curve = 0 if abs(b[1] - a[1]) < 0.3 else 0.13 * (1 if number % 2 else -1)
        style = '-[' if kind == 'inhibition' else '-' if kind in {'association', 'physical'} else '-|>'
        arrow = FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=15, linewidth=1.6,
                                color=color, connectionstyle=f'arc3,rad={curve}', zorder=2,
                                linestyle='--' if kind in {'association', 'hypothesis'} else '-')
        ax.add_patch(arrow)
        midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        ax.text(midpoint[0], midpoint[1] + 0.13, str(number), color=color, ha='center', va='bottom',
                fontsize=8, bbox={'facecolor': 'white', 'edgecolor': 'none', 'pad': 0.3}, zorder=5)
    title = model.get('title', 'Scientific figure')
    ax.text(0.70, height - 0.45, title, fontsize=17, weight='bold', color=INK, va='top')
    legend = '; '.join(f"{i}. {e['kind']}" + (f" ({e['label']})" if e.get('label') else '') for i, e in enumerate(edges, 1))
    if legend:
        ax.text(0.70, 0.35, wrap(legend, max(72, int(width * 11))), fontsize=8.5, color='#525c61', va='bottom')
    destination.mkdir(parents=True, exist_ok=True)
    fig.savefig(destination / 'figure.svg', format='svg', bbox_inches='tight', pad_inches=0.12)
    fig.savefig(destination / 'figure.pdf', format='pdf', bbox_inches='tight', pad_inches=0.12)
    fig.savefig(destination / 'figure.png', format='png', bbox_inches='tight', pad_inches=0.12, dpi=240)
    plt.close(fig)
    return {'nodes': len(nodes), 'edges': len(edges), 'positions': positions, 'legend': legend}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('model')
    parser.add_argument('output')
    args = parser.parse_args()
    source = Path(args.model)
    model = json.loads(source.read_text(encoding='utf-8'))
    destination = Path(args.output)
    report = draw(model, destination)
    shutil.copy2(source, destination / 'figure-model.json') if source.resolve() != (destination / 'figure-model.json').resolve() else None
    report['model_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    report['source_locators'] = {n['id']: n['source'] for n in model['nodes']}
    (destination / 'figure-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': 'rendered', 'output': str(destination), 'nodes': report['nodes'], 'edges': report['edges']}))


if __name__ == '__main__':
    main()
