#!/usr/bin/env python3
"""Draw an evidence-linked graph as editable SVG and render local previews."""

import argparse
from collections import Counter, defaultdict, deque
from copy import deepcopy
from hashlib import sha256
from heapq import heappop, heappush
from itertools import count
import json
from math import isfinite
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unicodedata
from xml.sax.saxutils import escape, quoteattr
import zlib


VERSION = '1.1.0'
IDENTIFIER = re.compile(r'^[a-zA-Z][a-zA-Z0-9_.-]{0,63}$')
HEX_COLOR = re.compile(r'^#[0-9a-fA-F]{6}$')
SIDES = {'left', 'right', 'top', 'bottom'}
PORT_DIRECTIONS = {'in', 'out', 'both'}
FLOW = {'material', 'energy', 'signal', 'optical', 'electrical', 'thermal', 'fluid', 'data', 'mechanical', 'gas', 'sample', 'waste'}
EDGE = {  # color, dash pattern, start marker, end marker, reader-facing name
    'dependency': ('#3b5163', '', '', 'open', 'Depends on / proceeds to'),
    'sequence': ('#3b5163', '', '', 'triangle', 'Sequence'),
    'activation': ('#17745d', '', '', 'triangle', 'Activation'),
    'inhibition': ('#a73a47', '', '', 'bar', 'Inhibition'),
    'binding': ('#5b5685', '', 'open', 'open', 'Binding'),
    'association': ('#646b79', '4 4', '', '', 'Association'),
    'modification': ('#704584', '7 3', '', 'diamond', 'Modification'),
    'transport': ('#155f91', '', '', 'open', 'Transport'),
    'feedback': ('#984b24', '7 4', '', 'triangle', 'Feedback'),
    'physical': ('#586873', '', '', '', 'Physical connection'),
    'material': ('#0e6f67', '', '', 'triangle', 'Material flow'),
    'energy': ('#9a560c', '9 3', '', 'triangle', 'Energy flow'),
    'signal': ('#614587', '3 4', '', 'triangle', 'Signal'),
    'optical': ('#7e5618', '7 4', '', 'open', 'Optical path'),
    'electrical': ('#64468c', '3 3', '', 'triangle', 'Electrical path'),
    'thermal': ('#974a23', '7 3', '', 'diamond', 'Thermal path'),
    'fluid': ('#0e6f67', '', '', 'triangle', 'Fluid flow'),
    'data': ('#236286', '3 4', '', 'triangle', 'Data flow'),
    'mechanical': ('#5e6671', '9 3', '', 'open', 'Mechanical path'),
    'gas': ('#0e6f67', '8 4', '', 'triangle', 'Gas flow'),
    'sample': ('#197281', '', '', 'triangle', 'Sample path'),
    'waste': ('#8e5e23', '8 4', '', 'triangle', 'Waste outlet'),
    'uncertain': ('#68737b', '2 5', '', 'open', 'Uncertain direction or interpretation'),
}
UNDIRECTED_LAYOUT = {'feedback', 'physical', 'association'}

# Symbols share a 28 by 28 view box and are independent of node dimensions.
SYMBOLS = {
    'source': '<circle cx="12" cy="14" r="7"/><path d="M19 14H28M22 10l5 4-5 4"/>',
    'reservoir': '<path d="M3 5v18h22V5M3 15c4-4 7 3 11 0s7-2 11 0"/>',
    'pump': '<circle cx="14" cy="14" r="9"/><path d="M1 14h4m18 0h4m-17-4 9 4-9 4z"/>',
    'valve': '<path d="M2 8l24 12V8L2 20zM14 4v10m-4-10h8"/>',
    'junction': '<path d="M2 14h24M14 14V4M14 14v10"/><circle cx="14" cy="14" r="2"/>',
    'chamber': '<rect x="4" y="4" width="20" height="20" rx="3"/><path d="M7 18h14M1 14h3m20 0h3"/>',
    'detector': '<rect x="5" y="5" width="19" height="18" rx="2"/><path d="M1 14h4m3 4 4-6 3 4 5-7"/>',
    'controller': '<rect x="4" y="5" width="20" height="15" rx="2"/><path d="M14 20v4m-5 0h10M8 11h12m-12 4h7"/>',
    'collector': '<path d="M5 4h18l-5 10v8l-8 3V14zM9 9h10"/>',
    'filter': '<path d="M2 14h4m16 0h4M6 7h16v14H6zM9 18l8-8m-2 8 4-4"/>',
    'heater': '<path d="M4 22h20M8 19c-5-6 5-7 1-13m5 13c-5-6 5-7 1-13m5 13c-5-6 5-7 1-13"/>',
    'lens': '<path d="M4 14h20M14 3c8 6 8 16 0 22-8-6-8-16 0-22z"/>',
    'sample': '<path d="M11 4h6m-5 0v8L6 22c-1 2 1 3 3 3h10c2 0 4-1 3-3l-6-10V4M9 19h10"/>',
    'waste': '<path d="M7 8h14l-1 17H8zM4 8h20m-14 0V4h8v4m-6 4v9m4-9v9"/>',
    'instrument': '<rect x="3" y="5" width="22" height="18" rx="2"/><path d="M7 17h14M9 13l3-4 4 4 3-2"/>',
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def attr(value):
    return quoteattr(xml_text(value))


def clean(value):
    return escape(xml_text(value))


def xml_text(value):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]', ' ', str(value))


def display_width(text):
    return sum(0 if unicodedata.combining(c) else 1.04 if unicodedata.east_asian_width(c) in 'WF' else 0.64 for c in text)


def wrap(text, units):
    lines = []
    line = ''
    for token in re.findall(r'\S+|\n', text):
        if token == '\n':
            lines.append(line)
            line = ''
            continue
        candidate = f'{line} {token}' if line else token
        if display_width(candidate) <= units:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ''
        for char in token:
            if display_width(line + char) > units:
                lines.append(line)
                line = ''
            line += char
    if line:
        lines.append(line)
    return lines or ['']


def records(items, section):
    if not isinstance(items, list):
        raise ValueError(f'{section} must be a list')
    indexed = {}
    for item in items:
        key = item.get('id', '') if isinstance(item, dict) else ''
        if not isinstance(key, str) or not IDENTIFIER.fullmatch(key) or key in indexed:
            raise ValueError(f'{section} needs unique stable IDs: {key!r}')
        indexed[key] = item
    return indexed


def apply_edits(spec, original):
    """Apply ID-based edits without recreating unrelated nodes or edges."""
    if not isinstance(spec, list) or not spec:
        raise ValueError('edit must contain a nonempty list of operations')
    changes = []
    permitted = {
        'nodes': {'label', 'caption', 'group', 'category', 'symbol', 'kind', 'ports', 'source', 'aliases', 'order', 'value'},
        'edges': {'label', 'source', 'target', 'kind', 'from_port', 'to_port', 'evidence', 'qualifier'},
        'groups': {'label', 'source', 'order'}, 'categories': {'label', 'color', 'shape', 'source'},
    }
    for update in spec:
        section, key = update.get('section'), update.get('id')
        if section not in permitted or not isinstance(key, str) or not IDENTIFIER.fullmatch(key):
            raise ValueError(f'Invalid edit section or ID: {section!r} / {key!r}')
        items = records(original.setdefault(section, []), section)
        before = items.get(key)
        action, fields = update.get('action'), update.get('fields', {})
        if not isinstance(fields, dict) or not fields.keys() <= permitted[section]:
            raise ValueError(f'Unsupported edit fields in {section}: {key}')
        if action == 'update' and before is not None and fields:
            items[key] = {**before, **fields}
        elif action == 'add' and before is None and fields:
            items[key] = {'id': key, **fields}
        elif action == 'remove' and before is not None and not fields:
            del items[key]
        else:
            raise ValueError(f'Cannot {action} {section}/{key}')
        original[section] = list(items.values())
        changes.append({'section': section, 'id': key, 'action': action, 'before': before, 'after': items.get(key)})
    return changes


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def apply_encoding(spec):
    """Apply the author's explicit, half-open bins to evidenced node values."""
    if 'encoding' not in spec:
        return spec
    presentation = deepcopy(spec)
    setup = presentation['encoding']
    if not setup.get('name') or not setup.get('source'):
        raise ValueError('Numeric color encoding requires an evidenced scale name')
    bins = records(setup.get('bins', []), 'encoding bins')
    if not 2 <= len(bins) <= 9:
        raise ValueError('Numeric color encoding needs 2–9 documented bins')
    categories = presentation.setdefault('categories', [])
    existing = records(categories, 'categories')
    unit = setup.get('unit', '')
    previous = None
    for i, (key, entry) in enumerate(bins.items()):
        lower, upper = entry.get('min'), entry.get('max')
        if ((lower is None and i != 0) or (upper is None and i != len(bins) - 1)
                or any(x is not None and not finite_number(x) for x in (lower, upper))
                or (lower is not None and upper is not None and lower >= upper)
                or (i and previous != lower)):
            raise ValueError('Numeric bins must be ordered, contiguous half-open ranges with optional open outer bounds')
        previous = upper
        if key in existing:
            raise ValueError(f'Numeric bin reuses a category ID: {key}')
        expression = f'< {upper:g}' if lower is None else f'≥ {lower:g}' if upper is None else f'[{lower:g}, {upper:g})'
        display = ' '.join(str(part) for part in (setup['name'], expression, unit) if part)
        categories.append({'id': key, 'label': display, 'color': entry.get('color'), 'shape': entry.get('shape', 'rounded'),
                           'source': entry.get('source', setup['source']), 'legend_always': True})
    for node in presentation.get('nodes', []):
        if 'value' not in node:
            continue
        val = node['value']
        if not finite_number(val) or node.get('category') or not node.get('source'):
            raise ValueError(f"Numeric value for {node['id']} requires a number and its locator without a competing color category")
        assigned = next((key for key, entry in bins.items()
                         if (entry.get('min') is None or val >= entry['min']) and (entry.get('max') is None or val < entry['max'])), None)
        if not assigned:
            raise ValueError(f"Value for {node['id']} is outside the documented color scale")
        node['category'] = assigned
        readout = f"{setup['name']} {val:g} {unit}".strip()
        node['caption'] = f"{node['caption']}\n{readout}" if node.get('caption') else readout
    return presentation


def validate(spec):
    if not isinstance(spec.get('case_id'), (str, int)) or not str(spec['case_id']).strip():
        raise ValueError('case_id is required and must identify the input')
    if not isinstance(spec.get('title'), str) or not spec['title'].strip():
        raise ValueError('A source-backed diagram title is required')
    groups = records(spec.get('groups', []), 'groups')
    categories = records(spec.get('categories', []), 'categories')
    nodes = records(spec.get('nodes', []), 'nodes')
    edges = records(spec.get('edges', []), 'edges')
    if not nodes or len(nodes) > 72 or len(edges) > 150:
        raise ValueError('Render a focused panel with 1–72 nodes and at most 150 edges')
    warnings = []
    for g in groups.values():
        if not g.get('source'):
            warnings.append(f"No evidence locator for group {g['id']}")
    for category in categories.values():
        if not HEX_COLOR.fullmatch(str(category.get('color', ''))) or category.get('shape', 'rounded') not in ('rounded', 'square', 'pill'):
            raise ValueError(f"Invalid category color or shape: {category['id']}")
        if not category.get('source'):
            warnings.append(f"No evidence locator for category {category['id']}")
    ports = {}
    for key, node in nodes.items():
        if not isinstance(node.get('label'), str) or not node['label'].strip():
            raise ValueError(f'Missing node label: {key}')
        if node.get('group') and node['group'] not in groups:
            raise ValueError(f'Unknown group for {key}: {node["group"]}')
        if node.get('category') and node['category'] not in categories:
            raise ValueError(f'Unknown category for {key}: {node["category"]}')
        if node.get('symbol') and node['symbol'] not in SYMBOLS:
            raise ValueError(f'Unknown apparatus symbol for {key}: {node["symbol"]}')
        if not node.get('source'):
            warnings.append(f'No evidence locator for node {key}')
        ports[key] = records(node.get('ports', []), f'ports of {key}')
        for port in ports[key].values():
            if port.get('side') not in SIDES or port.get('direction') not in PORT_DIRECTIONS or port.get('flow') not in FLOW:
                raise ValueError(f"Invalid side/direction/flow for {key}/{port['id']}")
        if max(Counter(p['side'] for p in ports[key].values()).values(), default=0) > 6:
            raise ValueError(f'More than six ports on a single side of {key}; use an explicit junction')
    for key, edge in edges.items():
        if edge.get('kind') not in EDGE or edge.get('source') not in nodes or edge.get('target') not in nodes:
            raise ValueError(f'Unrecognized edge kind or a missing endpoint: {key}')
        if not edge.get('evidence'):
            warnings.append(f'No evidence locator for edge {key}')
        if bool(edge.get('from_port')) != bool(edge.get('to_port')):
            raise ValueError(f'Specify both ports or leave both unspecified for {key}')
        if not edge.get('from_port'):
            if edge['kind'] in FLOW and any(ports[edge[k]] for k in ('source', 'target')):
                raise ValueError(f'Flow edge {key} must identify both ports when components expose ports')
            continue
        source = ports[edge['source']].get(edge['from_port'])
        target = ports[edge['target']].get(edge['to_port'])
        if not source or not target:
            raise ValueError(f'Unknown port referenced in {key}')
        if source['direction'] == 'in' or target['direction'] == 'out':
            raise ValueError(f'Edge {key} goes against declared port directions')
        if source['flow'] != target['flow'] or (edge['kind'] in FLOW and edge['kind'] != source['flow']):
            raise ValueError(f'Mismatched flow type in {key}: {source["flow"]} to {target["flow"]}')
    return groups, categories, nodes, edges, ports, warnings


def order_value(item):
    value = item.get('order', 0)
    if not finite_number(value) or not -10**6 <= value <= 10**6:
        raise ValueError(f"order must be numeric: {item['id']}")
    return value


def ranks(nodes, edges):
    """Preserve precedence by retaining a directed acyclic subset for layout."""
    downstream = {key: [] for key in nodes}
    upstream = {key: [] for key in nodes}

    def reaches(start, end):
        frontier, seen = [start], {start}
        while frontier:
            node = frontier.pop()
            if node == end:
                return True
            for follower in downstream[node]:
                if follower not in seen:
                    frontier.append(follower)
                    seen.add(follower)
        return False

    for edge in edges.values():
        if edge['kind'] in UNDIRECTED_LAYOUT:
            continue
        start, end = edge['source'], edge['target']
        if not reaches(end, start):
            downstream[start].append(end)
            upstream[end].append(start)
    pending = {key: len(value) for key, value in upstream.items()}
    work = deque(key for key, n in pending.items() if n == 0)
    rank = dict.fromkeys(nodes, 0)
    while work:
        node = work.popleft()
        for follower in downstream[node]:
            rank[follower] = max(rank[follower], rank[node] + 1)
            pending[follower] -= 1
            if pending[follower] == 0:
                work.append(follower)
    return rank, upstream


def place_nodes(groups, nodes, edges, ports, header_bottom):
    rank, upstream = ranks(nodes, edges)
    columns = defaultdict(list)
    cards = {}
    band_order = sorted(groups, key=lambda key: order_value(groups[key]))
    if any(not node.get('group') for node in nodes.values()):
        band_order.append('')
    for i, (key, node) in enumerate(nodes.items()):
        lines = wrap(node['label'], 19)
        captions = wrap(node['caption'], 25) if node.get('caption') else []
        icon = 34 if node.get('symbol') else 0
        side_counts = Counter(port['side'] for port in ports[key].values())
        width = max(144, max(display_width(line) * 16 for line in lines) + 30 + icon,
                    max((display_width(line) * 12 for line in captions), default=0) + 30 + icon)
        height = max(65, 26 + len(lines) * 20 + len(captions) * 15,
                     (max(side_counts['left'], side_counts['right']) + 1) * 14)
        cards[key] = {'w': round(width), 'h': height, 'lines': lines, 'captions': captions, 'index': i}
        columns[rank[key]].append(key)
    outgoing_labels = defaultdict(list)
    for edge in edges.values():
        if edge.get('label') and rank[edge['target']] == rank[edge['source']] + 1:
            outgoing_labels[rank[edge['source']]].extend(wrap(edge['label'], 12))
    x = 66
    for level, members in sorted(columns.items()):
        col_width = max(cards[key]['w'] for key in members)
        for key in members:
            cards[key]['x'] = x + (col_width - cards[key]['w']) // 2
        gap = min(155, max((round(display_width(line) * 13) + 29 for line in outgoing_labels[level]), default=0))
        x += col_width + max(86, gap) + min(38, len(members) * 3)
    width = max(640, x - 20)
    y = header_bottom
    bands = []
    for band in band_order:
        band_start = y + 14
        heading = wrap(groups[band].get('label', band), (width - 82) / 14) if band else []
        y = band_start + max(34, 31 + 16 * len(heading))
        band_bottom = y
        order = {}
        for level, members in sorted(columns.items()):
            local = [key for key in members if nodes[key].get('group', '') == band]

            def preferred(key):
                parents = [order[parent] for parent in upstream[key] if parent in order]
                return order_value(nodes[key]), sum(parents) / len(parents) if parents else cards[key]['index'], cards[key]['index']

            local.sort(key=preferred)
            next_y = y
            for idx, key in enumerate(local):
                cards[key]['y'] = next_y
                order[key] = idx
                next_y += cards[key]['h'] + 50
            band_bottom = max(band_bottom, next_y - 22)
        if band:
            bands.append((band, band_start, band_bottom, heading))
        y = band_bottom
    return cards, bands, width, y + 30


def endpoint(card, side, slot, total):
    x, y, w, h = (card[k] for k in ('x', 'y', 'w', 'h'))
    if side in ('left', 'right'):
        position = (x if side == 'left' else x + w, y + round(h * (slot + 1) / (total + 1)))
        dx, dy = (-13 if side == 'left' else 13), 0
    else:
        position = (x + round(w * (slot + 1) / (total + 1)), y if side == 'top' else y + h)
        dx, dy = 0, (-13 if side == 'top' else 13)
    return position, (position[0] + dx, position[1] + dy)


def terminals(cards, edges, ports):
    choices = {}
    all_ports = defaultdict(list)
    for node, values in ports.items():
        for key, value in values.items():
            all_ports[node, value['side']].append(('named', key))
    for key, edge in edges.items():
        start, end = edge['source'], edge['target']
        if edge.get('from_port'):
            from_port, to_port = edge['from_port'], edge['to_port']
            choices[key] = ((start, ports[start][from_port]['side'], ('named', from_port)),
                            (end, ports[end][to_port]['side'], ('named', to_port)))
            continue
        start_side, end_side = ('right', 'left') if cards[start]['x'] <= cards[end]['x'] else ('left', 'right')
        if cards[start]['x'] == cards[end]['x']:
            start_side, end_side = ('bottom', 'top') if cards[start]['y'] < cards[end]['y'] else ('top', 'left')
        start_token, end_token = ('source', key), ('target', key)
        all_ports[start, start_side].append(start_token)
        all_ports[end, end_side].append(end_token)
        choices[key] = ((start, start_side, start_token), (end, end_side, end_token))
    fixed = {}
    for (node, side), values in all_ports.items():
        named = [token for token in values if token[0] == 'named']
        virtual = [token for token in values if token[0] != 'named']
        for idx, token in enumerate(named):
            fixed[node, side, token] = endpoint(cards[node], side, idx, len(named))
        for idx, token in enumerate(virtual):
            fixed[node, side, token] = endpoint(cards[node], side, idx, len(virtual))
    return {key: (fixed[src], fixed[dst]) for key, (src, dst) in choices.items()}, fixed


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def segment_box(first, last, padding=0):
    return (min(first[0], last[0]) - padding, min(first[1], last[1]) - padding,
            max(first[0], last[0]) + padding, max(first[1], last[1]) + padding)


def reduce_path(path):
    points = []
    for point in path:
        if points and points[-1] == point:
            continue
        if len(points) > 1 and any(points[-2][axis] == points[-1][axis] == point[axis] for axis in (0, 1)):
            points[-1] = point
        else:
            points.append(point)
    return points


class Router:
    def __init__(self, cards, edge_ports, width, top, bottom, protected):
        self.boxes = [(c['x'] - 7, c['y'] - 7, c['x'] + c['w'] + 7, c['y'] + c['h'] + 7) for c in cards.values()]
        self.boxes.extend(protected)
        coords = [p[1] for endpoints in edge_ports.values() for p in endpoints]
        self.xs = sorted({30, width - 30, *(x for x, _ in coords), *(a for box in self.boxes for a in (box[0], box[2]))})
        self.ys = sorted({top + 8, bottom - 11, *(y for _, y in coords), *(a for box in self.boxes for a in (box[1], box[3]))})
        self.xi = {x: i for i, x in enumerate(self.xs)}
        self.yi = {y: i for i, y in enumerate(self.ys)}
        self.lines = Counter()
        self.blocked = set()
        for x1, y1, x2, y2 in self.boxes:
            for column in range(self.xi[x1], self.xi[x2] + 1):
                for row in range(self.yi[y1], self.yi[y2] + 1):
                    if column not in (self.xi[x1], self.xi[x2]) and row < self.yi[y2]:
                        self.blocked.add((column, row, 1))
                    if row not in (self.yi[y1], self.yi[y2]) and column < self.xi[x2]:
                        self.blocked.add((column, row, 0))

    def route(self, source, target):
        start, a = source
        end, b = target
        origin = self.xi[a[0]], self.yi[a[1]], -1
        destination = self.xi[b[0]], self.yi[b[1]]
        visited = {origin: 0}
        previous = {}
        queue = []
        tie = count()
        heappush(queue, (0, 0, next(tie), origin))
        while queue:
            _, cost, _, state = heappop(queue)
            if cost != visited[state]:
                continue
            cx, cy, direction = state
            if (cx, cy) == destination:
                trace = [end]
                while state != origin:
                    trace.append((self.xs[state[0]], self.ys[state[1]]))
                    state, link = previous[state]
                    self.lines[link] += 1
                trace.extend([a, start])
                return reduce_path(reversed(trace))
            for dx, dy, axis in ((1, 0, 0), (-1, 0, 0), (0, 1, 1), (0, -1, 1)):
                nx, ny = cx + dx, cy + dy
                if not (0 <= nx < len(self.xs) and 0 <= ny < len(self.ys)):
                    continue
                link = min(cx, nx), min(cy, ny), axis
                if link in self.blocked:
                    continue
                new = nx, ny, axis
                step = abs(self.xs[nx] - self.xs[cx]) + abs(self.ys[ny] - self.ys[cy])
                total = cost + step + (14 if direction in (0, 1) and direction != axis else 0) + self.lines[link] * (8 + step)
                if total < visited.get(new, float('inf')):
                    visited[new] = total
                    previous[new] = state, link
                    distance = abs(self.xs[nx] - b[0]) + abs(self.ys[ny] - b[1])
                    heappush(queue, (total + distance, total, next(tie), new))
        return []


def text_lines(x, baseline, lines, css, line_height, extra=''):
    return ''.join(f'<text x="{x}" y="{baseline + i * line_height}" class="{css}" {extra}>{clean(value)}</text>'
                   for i, value in enumerate(lines))


def marker_defs():
    forms = {'triangle': '<path d="M1 1l8 4-8 4z" fill="{color}"/>',
             'open': '<path d="M1 1l8 4-8 4" fill="none" stroke="{color}" stroke-width="1.4"/>',
             'bar': '<path d="M8 0v10" stroke="{color}" stroke-width="2"/>',
             'diamond': '<path d="M1 5l4-4 4 4-4 4z" fill="white" stroke="{color}" stroke-width="1.3"/>'}
    return ''.join(f'<marker id="marker-{kind}-{form}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto-start-reverse">{forms[form].format(color=color)}</marker>'
                   for kind, (color, _, start, end, _) in EDGE.items() for form in sorted({start, end} - {''}))


def edge_style(kind):
    color, dash, start, end, _ = EDGE[kind]
    return (f'stroke="{color}" stroke-width="1.9" fill="none" stroke-linejoin="round" '
            + (f'stroke-dasharray="{dash}" ' if dash else '')
            + (f'marker-start="url(#marker-{kind}-{start})" ' if start else '')
            + (f'marker-end="url(#marker-{kind}-{end})"' if end else ''))


def draw_svg(spec, validated):
    groups, categories, nodes, edges, ports, warnings = validated
    compact_label = spec.get('language') == 'zh'
    _, _, estimated_width, _ = place_nodes(groups, nodes, edges, ports, 0)
    titles = wrap(spec['title'], (estimated_width - 65) / 29)
    top = 35 + len(titles) * 33
    cards, bands, width, bottom = place_nodes(groups, nodes, edges, ports, top)
    edge_ports, fixed = terminals(cards, edges, ports)
    group_labels = [(23, start + 4, min(width - 22, 49 + round(14 * max(map(display_width, lines)))), start + 14 + 16 * len(lines))
                    for _, start, _, lines in bands]
    router = Router(cards, edge_ports, width, top, bottom, group_labels)
    paths = {key: router.route(*edge_ports[key]) for key in edges}
    strokes = [segment_box(a, b, 4) for path in paths.values() for a, b in zip(path, path[1:])]
    reservations = list(router.boxes)
    line_labels, indexed = [], []
    for key, edge in edges.items():
        path = paths[key]
        if not path:
            warnings.append(f'No obstacle-free route for {key}')
        label = edge.get('label', '')
        if not label and path:
            continue
        lines = wrap(label, 19)
        label_width = max(40, max(display_width(line) * 13 for line in lines) + 14)
        label_height = 10 + 15 * len(lines)
        segments = sorted(zip(path, path[1:]), key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]), reverse=True)
        candidate = None
        for first, last in segments:
            mx, my = (first[0] + last[0]) / 2, (first[1] + last[1]) / 2
            options = ((mx - label_width / 2, my - label_height - 5), (mx - label_width / 2, my + 5)) if first[1] == last[1] else (
                (mx + 7, my - label_height / 2), (mx - label_width - 7, my - label_height / 2))
            for left, up in options:
                rect = (left, up, left + label_width, up + label_height)
                if (left >= 23 and up >= top + 8 and rect[2] <= width - 23 and rect[3] <= bottom - 10
                        and not any(overlaps(rect, box) for box in reservations + strokes)):
                    candidate = rect
                    break
            if candidate:
                break
        if candidate:
            reservations.append(candidate)
            line_labels.append((key, candidate, lines))
        else:
            indexed.append((key, label, bool(path)))
    used = list(dict.fromkeys(edge['kind'] for edge in edges.values()))
    used_categories = [k for k in categories if categories[k].get('legend_always') or any(node.get('category') == k for node in nodes.values())]
    legends = [(kind, spec.get('legend_labels', {}).get(kind, EDGE[kind][4]), False) for kind in used]
    legends.extend((key, categories[key].get('label', key), True) for key in used_categories)
    legend_rows, current_x, legend_y = [], 30, bottom + 42
    for key, label, category in legends:
        legend_lines = wrap(str(label), max(16, int((width - 105) / 12)))
        space = max(120, 67 + round(max(display_width(line) for line in legend_lines) * 14))
        if current_x + space > width - 24 and current_x != 30:
            current_x = 30
            legend_y += max((len(row[2]) * 16 + 14 for row in legend_rows if row[5] == legend_y), default=32)
        legend_rows.append((key, label, legend_lines, category, current_x, legend_y))
        current_x += space
    if legend_rows:
        legend_y += max(len(r[2]) * 16 for r in legend_rows if r[5] == legend_y) + 21
    index_y = legend_y + 18
    indexed_rows = []
    for key, label, routed in indexed:
        edge = edges[key]
        joiner = ' → ' if edge['kind'] not in {'physical', 'association', 'binding'} else ' — '
        note = '' if routed else ('〔未布线〕' if compact_label else ' [route unavailable]')
        caption = f'{nodes[edge["source"]]["label"]}{joiner}{nodes[edge["target"]]["label"]}{note}'
        if label:
            caption += f' · {label}'
        lines = wrap(caption, (width - 105) / 14)
        indexed_rows.append((key, index_y + 25, lines))
        index_y += len(lines) * 17 + 7
    height = max(index_y + 30, bottom + 80)
    fonts = "'Noto Sans CJK SC','Microsoft YaHei','Noto Sans','DejaVu Sans',Arial,sans-serif"
    if 'font' in spec:
        font = str(spec['font'])
        if not re.fullmatch(r'[\w \-]{1,100}', font):
            raise ValueError('font must be a family name')
        fonts = f"'{font}',{fonts}"
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           f'<title>{clean(spec["title"])}</title>',
           '<style>text{font-family:' + clean(fonts) + ';fill:#182d3b}.title{font-size:29px;font-weight:700}.heading{font-size:14px;font-weight:700;fill:#435461}.node{font-size:16px;font-weight:600}.caption{font-size:12px;fill:#3e5261}.label{font-size:13px}.legend{font-size:14px}.index{font-size:13px}</style>',
           '<defs>' + marker_defs() + '</defs>',
           f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
           '<g id="layer-header" inkscape:groupmode="layer" inkscape:label="Title">', text_lines(30, 43, titles, 'title', 33), '</g>',
           '<g id="layer-groups" inkscape:groupmode="layer" inkscape:label="Groups">']
    for key, start, end, lines in bands:
        svg.append(f'<g id="group-{key}"><desc>{clean(json.dumps(groups[key].get("source"), ensure_ascii=False))}</desc><rect x="17" y="{start}" width="{width - 34}" height="{end - start}" rx="12" fill="#f4f7f9" stroke="#c2d0d8" stroke-dasharray="4 3"/>{text_lines(32, start + 23, lines, "heading", 16)}</g>')
    svg.append('</g><g id="layer-edges" inkscape:groupmode="layer" inkscape:label="Connections">')
    for key, path in paths.items():
        if path:
            points = ' '.join(f'{x},{y}' for x, y in path)
            edge = edges[key]
            svg.append(f'<g id="edge-{key}" data-from={attr(edge["source"])} data-to={attr(edge["target"])} data-kind={attr(edge["kind"])}><desc>{clean(json.dumps(edge, ensure_ascii=False))}</desc><polyline points="{points}" {edge_style(edge["kind"])}/></g>')
    svg.append('</g><g id="layer-nodes" inkscape:groupmode="layer" inkscape:label="Entities and components">')
    for key, card in cards.items():
        node = nodes[key]
        x, y, w, h = [card[name] for name in ('x', 'y', 'w', 'h')]
        category = categories.get(node.get('category'), {})
        color = category.get('color', '#38586c')
        rounding = {'square': 1, 'rounded': 9, 'pill': h / 2}[category.get('shape', 'rounded')]
        shift = 34 if card['lines'] and node.get('symbol') else 0
        base = y + (h - len(card['lines']) * 20 - len(card['captions']) * 15) / 2 + 15
        svg.append(f'<g id="node-{key}" data-kind={attr(node.get("kind", "entity"))}><desc>{clean(json.dumps(node, ensure_ascii=False))}</desc><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rounding}" fill="#fff" stroke="{color}" stroke-width="2.1"/>')
        if node.get('symbol'):
            svg.append(f'<g transform="translate({x + 12},{y + h / 2 - 14})" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{SYMBOLS[node["symbol"]]}</g>')
        svg.append(text_lines(x + 14 + shift, base, card['lines'], 'node', 20,
                              'font-style="italic"' if node.get('kind') == 'gene' else ''))
        svg.append(text_lines(x + 14 + shift, base + len(card['lines']) * 20 - 1, card['captions'], 'caption', 15))
        for port_key, port in ports[key].items():
            (px, py), _ = fixed[key, port['side'], ('named', port_key)]
            svg.append(f'<circle id="port-{key}-{port_key}" cx="{px}" cy="{py}" r="3.3" fill="#fff" stroke="{color}" stroke-width="1.6"><title>{clean(port.get("label", port_key))} · {clean(port["direction"])} · {clean(port["flow"])}</title></circle>')
        svg.append('</g>')
    svg.append('</g><g id="layer-edge-labels" inkscape:groupmode="layer" inkscape:label="Connection labels">')
    for key, (x1, y1, x2, y2), lines in line_labels:
        svg.append(f'<g id="label-{key}"><rect x="{x1}" y="{y1}" width="{x2 - x1}" height="{y2 - y1}" rx="4" fill="#fff" stroke="#dce5e9"/>{text_lines(x1 + 7, y1 + 15, lines, "label", 15)}</g>')
    svg.append('</g><g id="layer-legend" inkscape:groupmode="layer" inkscape:label="Legend">')
    if legend_rows:
        svg.append(f'<path d="M30 {bottom}H{width - 30}" stroke="#bfcdd4"/><text x="30" y="{bottom + 22}" class="heading">{"图例" if compact_label else "Legend"}</text>')
    for key, _, lines, is_category, x, y in legend_rows:
        if is_category:
            radius = {'square': 1, 'rounded': 4, 'pill': 7}[categories[key].get('shape', 'rounded')]
            svg.append(f'<rect x="{x}" y="{y - 11}" width="30" height="15" rx="{radius}" fill="#fff" stroke="{categories[key]["color"]}" stroke-width="2"/>')
        else:
            svg.append(f'<path d="M{x} {y - 4}h39" {edge_style(key)}/>')
        svg.append(text_lines(x + 51, y, lines, 'legend', 16))
    if indexed_rows:
        svg.append(f'<text x="30" y="{indexed_rows[0][1] - 21}" class="heading">{"连线注释" if compact_label else "Connection notes"}</text>')
    for key, baseline, lines in indexed_rows:
        color = EDGE[edges[key]['kind']][0]
        svg.append(f'<g id="note-{key}"><circle cx="36" cy="{baseline - 5}" r="3.5" fill="{color}"/>{text_lines(51, baseline, lines, "index", 17)}</g>')
    svg.append('</g></svg>')
    geometry = {'viewbox_px': [width, height], 'node_bounds': {k: [c[x] for x in ('x', 'y', 'w', 'h')] for k, c in cards.items()},
                'edge_routes': paths, 'labels_on_canvas': [entry[0] for entry in line_labels],
                'labels_in_key': [entry[0] for entry in indexed], 'legend_edge_kinds': used,
                'legend_categories': used_categories}
    return '\n'.join(svg), geometry


def browser_executable():
    options = [os.getenv('CHROMIUM_PATH'), shutil.which('chromium'), shutil.which('chromium-browser'),
               shutil.which('google-chrome'), shutil.which('chrome'), shutil.which('msedge')]
    for env in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        base = os.getenv(env)
        if base:
            options.extend(str(Path(base) / name) for name in ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'))
    for root in (Path.home() / '.cache/ms-playwright', Path(os.getenv('PLAYWRIGHT_BROWSERS_PATH', '/ms-playwright'))):
        options.extend(str(path) for pattern in ('chromium-*/chrome-linux*/chrome', 'chromium-*/chrome-win*/chrome.exe')
                       for path in sorted(root.glob(pattern), reverse=True))
    return next((str(Path(path)) for path in options if path and Path(path).is_file()), None)


def png_details(path, dpi):
    data = Path(path).read_bytes()
    if not data.startswith(b'\x89PNG\r\n\x1a\n') or len(data) < 33 or data[12:16] != b'IHDR':
        raise RuntimeError('Chromium output is not a PNG image')
    size = struct.unpack('>II', data[16:24])
    pixels_per_meter = round(dpi / .0254)
    payload = b'pHYs' + struct.pack('>IIB', pixels_per_meter, pixels_per_meter, 1)
    chunk = struct.pack('>I', 9) + payload + struct.pack('>I', zlib.crc32(payload))
    result, cursor = [data[:33], chunk], 33
    while cursor + 12 <= len(data):
        length = struct.unpack('>I', data[cursor:cursor + 4])[0]
        if data[cursor + 4:cursor + 8] != b'pHYs':
            result.append(data[cursor:cursor + length + 12])
        cursor += length + 12
    if cursor != len(data):
        raise RuntimeError('Unexpected PNG chunk boundary')
    path.write_bytes(b''.join(result))
    return list(size)


def await_browser_output(path, seconds=14):
    """Windows browser launchers may return while their child writes output."""
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        if path.is_file():
            try:
                with path.open('rb') as stream:
                    stream.seek(-min(path.stat().st_size, 64), os.SEEK_END)
                    tail = stream.read()
                if (path.suffix == '.pdf' and tail.rstrip().endswith(b'%%EOF')) or (path.suffix == '.png' and tail[-8:-4] == b'IEND'):
                    return
            except PermissionError:
                pass
        sleep(.18)
    raise RuntimeError(f'Chromium did not finish writing {path.name}')


def previews(svg, directory, size, dpi, browser):
    if not browser:
        return {}, ['Chromium / Chrome / Edge unavailable. Render diagram.svg to PNG and PDF with the available browser or vector tool.']
    width, height = size
    scale = dpi / 96
    pw, ph = round(width * scale), round(height * scale)
    results, problems = {}, []
    with TemporaryDirectory(prefix='research-diagram-', ignore_cleanup_errors=True) as temp:
        temp = Path(temp)
        # Browser receives only this renderer's SVG. Its wrapper keeps print and raster output tied to the same source.
        for kind, target_w, target_h in (('png', pw, ph), ('pdf', width, height)):
            if kind == 'png' and max(pw, ph) > 12000:
                problems.append('Requested PNG exceeds 12000 pixels per side. Use a lower preview DPI or split the work into panels.')
                continue
            html = temp / f'{kind}.html'
            html.write_text(f'<!doctype html><meta charset="utf-8"><style>@page{{size:{width}px {height}px;margin:0}}html,body{{margin:0;padding:0;width:{target_w}px;height:{target_h}px;overflow:hidden}}svg{{display:block;width:{target_w}px;height:{target_h}px}}</style>{svg}', encoding='utf-8')
            target = temp / f'diagram.{kind}'
            flag = f'--screenshot={target}' if kind == 'png' else f'--print-to-pdf={target}'
            command = [browser, '--headless=new', '--disable-gpu', '--disable-background-networking',
                       '--hide-scrollbars', '--no-first-run', '--disable-extensions', '--force-device-scale-factor=1',
                       '--no-pdf-header-footer', f'--user-data-dir={temp / (kind + "-profile")}',
                       f'--window-size={target_w},{target_h}', flag, html.as_uri()]
            if os.name != 'nt' and hasattr(os, 'geteuid') and os.geteuid() == 0:
                command.insert(1, '--no-sandbox')
            try:
                subprocess.run(command, capture_output=True, timeout=70, check=True)
                await_browser_output(target)
                if kind == 'png':
                    rendered = png_details(target, dpi)
                    if rendered != [target_w, target_h]:
                        raise RuntimeError(f'PNG dimensions {rendered} differ from requested {[target_w, target_h]}')
                    details = {'pixels': rendered, 'dpi_metadata': dpi, 'color_mode': 'browser RGB'}
                else:
                    if not target.read_bytes().startswith(b'%PDF-'):
                        raise RuntimeError('Chromium output is not a PDF document')
                    details = {'requested_page_points': [width * .75, height * .75], 'rendered': True}
                    for tool in ('pdfinfo', 'pdffonts'):
                        executable = shutil.which(tool)
                        if executable:
                            probe = subprocess.run([executable, str(target)], capture_output=True, text=True, timeout=20, check=True).stdout
                            if tool == 'pdfinfo':
                                pages = re.search(r'^Pages:\s+(\d+)', probe, re.M)
                                if not pages or pages.group(1) != '1':
                                    raise RuntimeError('PDF is not a single page')
                                details['printed_page'] = next((s.split(':', 1)[1].strip() for s in probe.splitlines() if s.startswith('Page size:')), '')
                            else:
                                details['font_check'] = probe.splitlines()[2:]
                destination = directory / target.name
                shutil.copyfile(target, destination)
                results[kind] = {'path': destination.name, 'sha256': sha256(destination.read_bytes()).hexdigest(), **details}
            except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
                problems.append(f'{kind.upper()} rendering failed: {exc}')
    return results, problems


def run(args):
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    raw = Path(args.spec).read_bytes()
    spec = json.loads(raw.decode('utf-8-sig'))
    changes = apply_edits(read_json(args.edits), spec) if args.edits else []
    presentation = apply_encoding(spec)
    validated = validate(presentation)
    svg, geometry = draw_svg(presentation, validated)
    svg_path = out / 'diagram.svg'
    svg_path.write_text(svg, encoding='utf-8')
    write_json(out / 'diagram.json', spec)
    artifacts = {'editable': {'path': 'diagram.svg', 'sha256': sha256(svg_path.read_bytes()).hexdigest()},
                 'model': {'path': 'diagram.json', 'sha256': sha256((out / 'diagram.json').read_bytes()).hexdigest()}}
    if args.svg_only:
        preview_issues = ['Preview generation skipped by request']
    else:
        rendered, preview_issues = previews(svg, out, geometry['viewbox_px'], args.dpi, args.browser or browser_executable())
        artifacts.update(rendered)
    uncertainty = spec.get('uncertainty', []) + validated[-1] + preview_issues
    audit = {'case_id': spec['case_id'], 'status': 'partial' if uncertainty else 'success', 'version': VERSION,
             'source_model_sha256': sha256(raw).hexdigest(), 'artifacts': artifacts, 'geometry': geometry,
             'node_evidence': {node['id']: node.get('source') for node in spec['nodes']},
             'edge_evidence': {edge['id']: edge.get('evidence') for edge in spec.get('edges', [])},
             'category_evidence': {item['id']: item.get('source') for item in presentation.get('categories', [])},
             'group_evidence': {item['id']: item.get('source') for item in spec.get('groups', [])},
             'changes': changes, 'uncertainty': uncertainty}
    write_json(out / 'diagram-audit.json', audit)
    print(json.dumps({'case_id': spec['case_id'], 'status': audit['status'], 'artifacts': sorted(artifacts)}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('spec', help='Evidence-linked diagram model in JSON')
    parser.add_argument('output', help='Directory for new SVG, previews and audit')
    parser.add_argument('--edits', help='Apply these ID-based edits before rendering')
    parser.add_argument('--dpi', type=int, default=192, choices=range(96, 601), metavar='96..600')
    parser.add_argument('--browser', help='Path to a Chromium / Chrome / Edge executable')
    parser.add_argument('--svg-only', action='store_true', help='Write the editable diagram before optional previews')
    args = parser.parse_args()
    try:
        run(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(2, f'diagram input or output error: {exc}\n')


if __name__ == '__main__':
    main()
