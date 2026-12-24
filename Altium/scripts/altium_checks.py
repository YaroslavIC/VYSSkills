"""Read-only checks on normalized JSON exports. No live CAD access."""
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path


def rows(data, key):
    values = data[key]
    if not isinstance(values, list) or not values:
        raise ValueError(key)
    return values


def name(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(key)
    return value


def bounds(row, key='box'):
    x, y, X, Y = row[key]
    if not all(map(math.isfinite, (x, y, X, Y))) or X <= x or Y <= y:
        raise ValueError(key)
    return x, y, X, Y


def inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def overlap(a, b):
    return all(a[i] < b[i+2] and b[i] < a[i+2] for i in (0, 1))


def groups(data, key):
    nets = defaultdict(set)
    seen = set()
    for r in rows(data, key):
        p = name(r, 'pin')
        if p in seen:
            raise ValueError('duplicate pin ' + p)
        seen.add(p)
        n = r['net']
        nets[(None, p) if n is None else (name(r, 'net'), None)].add(p)
    return {p: (n[0], pins) for n, pins in nets.items() for p in pins}


def connectivity(data):
    a, b = (groups(data, k) for k in ('expected', 'actual'))
    for p in sorted(a.keys() | b.keys()):
        if p not in a or p not in b:
            yield ['missing' if p in a else 'extra', p]
            continue
        n, old = a[p]
        m, new = b[p]
        if (n is None) != (m is None):
            yield ['NC changed', p, n, m]
        if old - new:
            yield ['split or missing', p, sorted(old - new)]
        if new - old:
            yield ['merge or extra', p, sorted(new - old)]
        if n != m and old == new and n is not None and m is not None:
            yield ['rename', p, n, m]


def compare(data, mode):
    def collect(key):
        result = Counter()
        for r in rows(data, key):
            if mode == 'symbols':
                if type(r['visible']) is not bool:
                    raise ValueError('visible')
                entry = tuple(name(r, k) for k in ('part','pin','function','type','side'))
                if type(r['order']) is not int:
                    raise ValueError('order')
                entry += (r['order'], r['visible'])
            else:
                entry = tuple(name(r, k) for k in ('pin','pad','role'))
            result[entry] += 1
        return result
    a, b = collect('expected'), collect('actual')
    for label, delta in [('missing', a-b), ('extra', b-a)]:
        for entry, count in sorted(delta.items()):
            yield [label, entry, count]


def geometry(data, mode):
    area = bounds(data, 'area')
    items = {}
    primary = {'silkscreen':'silk','placement':'component'}.get(mode)
    found = False
    for r in rows(data, 'objects'):
        ident, kind = name(r, 'id'), name(r, 'kind')
        found |= primary is None or primary == kind
        if ident in items:
            raise ValueError('duplicate id ' + ident)
        box = bounds(r)
        side = 'both' if not primary else name(r, 'side')
        if side not in ('top', 'bottom', 'both'):
            raise ValueError('side')
        if not inside(box, area):
            yield ['outside', ident]
        if kind == 'silk' and mode == 'silkscreen':
            t = r['text']
            if not isinstance(t, str) or not t.strip() or t.strip().startswith('.') or t != name(r,'expected'):
                yield ['silk', ident, t]
        if kind == 'component' and mode == 'placement':
            if not math.isfinite(r['angle']) or not math.isfinite(r['planned_angle']):
                raise ValueError('angle')
            if (box != bounds(r,'planned') or side != name(r,'planned_side')
                    or (r['angle'] - r['planned_angle']) % 360):
                yield ['placement', ident]
        for other, (b, s, k) in items.items():
            if primary and primary not in (k, kind):
                continue
            if s != side and 'both' not in (side, s):
                continue
            if kind == k == 'wire':
                continue
            if overlap(box, b):
                yield ['overlap candidate', other, ident]
        items[ident] = box, side, kind
    if not found:
        raise ValueError('missing ' + primary)


def check(mode, data):
    if mode == 'connectivity':
        return list(connectivity(data))
    if mode in ('symbols', 'pin_pad'):
        return list(compare(data, mode))
    if mode not in ('schematic_layout','placement','silkscreen'):
        raise ValueError(mode)
    return list(geometry(data, mode))


def main(mode):
    try:
        if len(sys.argv) != 2:
            raise ValueError('expected one JSON file')
        data = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'))
        issues = check(mode, data)
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        print(json.dumps({'error':str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps({'check':mode, 'findings':issues}, indent=2))
    return int(bool(issues))
