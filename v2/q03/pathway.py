"""Render a source-linked biological pathway from an explicit relation model."""
import argparse
import json
import unicodedata
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

for _family in ('Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', 'SimHei', 'WenQuanYi Zen Hei'):
    if any(font.name == _family for font in font_manager.fontManager.ttflist):
        plt.rcParams['font.family'] = _family
        break
plt.rcParams['axes.unicode_minus'] = False

TYPES = {'gene', 'protein', 'complex', 'cell', 'phenotype'}
KINDS = {'activation', 'inhibition', 'binding', 'modification', 'transport', 'association', 'hypothesis'}
COLORS = {'activation': '#167c68', 'inhibition': '#bd4c46', 'binding': '#6e62a3',
          'modification': '#bc7a25', 'transport': '#3279a8', 'association': '#68737a',
          'hypothesis': '#8b687b'}


def validate(model):
    entities = model.get('entities', [])
    relations = model.get('relations', [])
    ids = [x.get('id') for x in entities]
    if not entities or len(set(ids)) != len(ids) or any(not x for x in ids):
        raise ValueError('entities must be nonempty and have unique ids')
    for item in entities:
        if not item.get('label') or item.get('type') not in TYPES or not item.get('evidence'):
            raise ValueError('Each entity needs label, supported type, and evidence: ' + str(item.get('id')))
    seen = set()
    for relation in relations:
        rid = relation.get('id')
        if not rid or rid in seen:
            raise ValueError('relations need unique ids')
        seen.add(rid)
        if relation.get('source') not in ids or relation.get('target') not in ids:
            raise ValueError('relation refers to an unknown entity: ' + rid)
        if relation.get('kind') not in KINDS or not relation.get('evidence'):
            raise ValueError('relation needs a supported kind and evidence: ' + rid)
        if relation['source'] == relation['target']:
            raise ValueError('self-relations require a separate, explicitly routed drawing')
    return entities, relations


def wrap(value, width=20):
    value = str(value)
    wide = sum(unicodedata.east_asian_width(char) in {'F', 'W'} for char in value)
    effective_width = 14 if wide > len(value) * 0.25 else width
    return '\n'.join(textwrap.wrap(value, effective_width, break_long_words=True, break_on_hyphens=False))


def ranks(entities, relations):
    ids = [x['id'] for x in entities]
    directed = [r for r in relations if r.get('directed', r['kind'] not in {'binding', 'association'})]
    adjacency = {entity_id: [] for entity_id in ids}
    for edge in directed:
        adjacency[edge['source']].append(edge['target'])

    # Collapse feedback cycles before ranking so coordinates follow graph structure,
    # not the order in which the paper happened to mention entities.
    index = 0
    stack, active = [], set()
    indexes, lowlinks, components = {}, {}, []

    def connect(node):
        nonlocal index
        indexes[node] = lowlinks[node] = index
        index += 1
        stack.append(node)
        active.add(node)
        for target in adjacency[node]:
            if target not in indexes:
                connect(target)
                lowlinks[node] = min(lowlinks[node], lowlinks[target])
            elif target in active:
                lowlinks[node] = min(lowlinks[node], indexes[target])
        if lowlinks[node] == indexes[node]:
            component = []
            while True:
                member = stack.pop()
                active.remove(member)
                component.append(member)
                if member == node:
                    break
            components.append(component)

    for entity_id in ids:
        if entity_id not in indexes:
            connect(entity_id)

    component_of = {entity_id: group for group, members in enumerate(components) for entity_id in members}
    outgoing = {group: set() for group in range(len(components))}
    indegree = {group: 0 for group in range(len(components))}
    for edge in directed:
        source, target = component_of[edge['source']], component_of[edge['target']]
        if source != target and target not in outgoing[source]:
            outgoing[source].add(target)
            indegree[target] += 1

    ready = [group for group, degree in indegree.items() if degree == 0]
    component_rank = {group: 0 for group in ready}
    while ready:
        group = ready.pop(0)
        for target in outgoing[group]:
            component_rank[target] = max(component_rank.get(target, 0), component_rank[group] + 1)
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
    rank = {entity_id: component_rank[component_of[entity_id]] for entity_id in ids}
    feedback = [sorted(members) for members in components if len(members) > 1]
    return rank, feedback


def render(model, output):
    entities, relations = validate(model)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    compartments = list(dict.fromkeys(e.get('compartment', 'Unspecified') for e in entities))
    rank, feedback_components = ranks(entities, relations)
    columns = max(rank.values(), default=0) + 1
    buckets = {}
    for entity in entities:
        key = (entity.get('compartment', 'Unspecified'), rank[entity['id']])
        buckets.setdefault(key, []).append(entity)
    row_counts = {c: max((len(buckets.get((c, x), [])) for x in range(columns)), default=1) for c in compartments}
    width = max(8.5, 3.5 * columns + 1.2)
    key_items = [wrap(f"{i}. {edge['kind']}: {edge.get('label', '')}", width=72)
                 for i, edge in enumerate(relations, 1)]
    key_lines = sum(item.count('\n') + 1 for item in key_items)
    key_height = (0.20 * key_lines + 0.25) if relations else 0
    height = max(4.8, 2.0 + key_height + sum(max(2.0, 1.45 * count) for count in row_counts.values()))
    fig, ax = plt.subplots(figsize=(width, height), dpi=180)
    ax.set(xlim=(0, width), ylim=(0, height)); ax.axis('off')
    box_w, box_h = 2.45, .86
    x_gap = (width - 1.0 - box_w) / max(1, columns - 1)
    centers, bounds = {}, {}
    top = height - key_height - 1.0
    for compartment in compartments:
        lane_h = max(2.0, 1.45 * row_counts[compartment])
        bottom = top - lane_h
        ax.axhspan(bottom, top, xmin=.025, xmax=.975, facecolor='#f6f8f8', edgecolor='#dce2e3', linewidth=.7, zorder=0)
        ax.text(.18, top - .16, compartment, fontsize=9, color='#59676c', va='top')
        for column in range(columns):
            items = buckets.get((compartment, column), [])
            spacing = lane_h / (len(items) + 1)
            for row, item in enumerate(items, 1):
                x = .55 + column * x_gap
                y = top - row * spacing - box_h / 2
                color = {'gene': '#e9f0f5', 'protein': '#e8f2ed', 'complex': '#f2edf7',
                         'cell': '#f7f0e5', 'phenotype': '#f6ecec'}[item['type']]
                patch = FancyBboxPatch((x, y), box_w, box_h, boxstyle='round,pad=.04,rounding_size=.08',
                                       facecolor=color, edgecolor='#66777c', linewidth=1.0, zorder=3)
                ax.add_patch(patch)
                ax.text(x + box_w/2, y + box_h*.57, wrap(item['label']), ha='center', va='center', fontsize=10, zorder=4)
                ax.text(x + box_w/2, y + .07, item['type'], ha='center', va='bottom', fontsize=7.5, color='#536269', zorder=4)
                centers[item['id']] = (x + box_w/2, y + box_h/2)
                bounds[item['id']] = (x, y)
        top = bottom - .10
    edge_audit = []
    for index, edge in enumerate(relations):
        a, b = centers[edge['source']], centers[edge['target']]
        color = COLORS[edge['kind']]
        start = (bounds[edge['source']][0] + box_w, a[1]) if b[0] >= a[0] else (bounds[edge['source']][0], a[1])
        end = (bounds[edge['target']][0], b[1]) if b[0] >= a[0] else (bounds[edge['target']][0] + box_w, b[1])
        directed = edge.get('directed', edge['kind'] not in {'binding', 'association'})
        style = '-|>' if directed and edge['kind'] != 'inhibition' else ('-[' if edge['kind'] == 'inhibition' else '-')
        curve = .08 * ((index % 3) - 1)
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=13, linewidth=1.45,
                                     color=color, linestyle='--' if edge['kind'] == 'hypothesis' else '-',
                                     connectionstyle=f'arc3,rad={curve}', zorder=2))
        midpoint = ((start[0]+end[0])/2, (start[1]+end[1])/2)
        ax.text(*midpoint, str(index+1), fontsize=7.5, color=color, ha='center', va='center',
                bbox={'facecolor':'white','edgecolor':'none','pad':1.0}, zorder=5)
        edge_audit.append({'id': edge['id'], 'kind': edge['kind'], 'source': edge['source'], 'target': edge['target'],
                           'directed': directed, 'evidence': edge['evidence'], 'legend_index': index+1})
    ax.text(.25, height-.28, model.get('title', 'Biological mechanism'), fontsize=15, weight='bold', va='top', color='#233238')
    key = '\n'.join(key_items)
    if key:
        ax.text(.3, .12, key, fontsize=7.6, va='bottom', color='#435158', linespacing=1.2)
    for ext in ('svg', 'pdf', 'png'):
        fig.savefig(output / f'pathway.{ext}', bbox_inches='tight', pad_inches=.12, dpi=240)
    plt.close(fig)
    audit = {'title': model.get('title'), 'entity_positions': centers, 'relation_audit': edge_audit,
             'feedback_components': feedback_components,
             'entity_evidence': {e['id']: e['evidence'] for e in entities},
             'uncertain_relations': [e['id'] for e in relations if e['kind'] == 'hypothesis'],
             'status': 'rendered_pending_visual_and_scientific_review'}
    (output / 'pathway-model.json').write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding='utf-8')
    (output / 'pathway-audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding='utf-8')
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model'); parser.add_argument('output')
    args = parser.parse_args()
    render(json.loads(Path(args.model).read_text(encoding='utf-8')), args.output)


if __name__ == '__main__':
    main()
