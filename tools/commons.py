#!/usr/bin/env python3
"""Inventory every COMMON block in the VOACAP Fortran and flag layout clashes.

Fortran COMMON is raw storage: two files may declare the same block with
different member names/shapes and still share memory word-for-word.  The JS
port must reproduce exactly that aliasing, so this tool lists, per block,
each distinct layout as a sequence of (name, type, words) and reports blocks
whose layouts differ between files (word offsets where members start).

    python3 tools/commons.py [srcdir ...]          # summary of clashes
    python3 tools/commons.py --block TWO           # every layout of /TWO/
"""
import os
import re
import sys
from collections import defaultdict

SRC = os.path.join(os.path.dirname(__file__), '..', 'ref', 'voacapl', 'src')


def logical_lines(path):
    """Fixed-form source -> list of (unit_name, statement) with continuations joined."""
    out, cur = [], None
    for raw in open(path, encoding='latin-1'):
        line = raw.rstrip('\n')
        if not line.strip() or line[0] in 'cC*!dD':
            continue
        if line.startswith('#'):
            continue
        if len(line) > 5 and line[5] not in ' 0' and not line[:5].strip():
            if cur is not None:
                cur += line[6:]
            continue
        if cur is not None:
            out.append(cur)
        cur = line[6:] if len(line) > 6 else ''
    if cur is not None:
        out.append(cur)
    res = []
    for s in out:
        s = re.sub(r'!.*$', '', s)       # trailing comments (no strings with ! here)
        res.append(s.strip())
    return res


def split_top(s):
    """Split on commas not inside parentheses."""
    parts, depth, cur = [], 0, ''
    for ch in s:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur)
            cur = ''
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return [p.strip() for p in parts]


def dims_words(dims, params):
    n = 1
    for d in split_top(dims):
        if ':' in d:
            lo, hi = d.split(':')
            n *= ev(hi, params) - ev(lo, params) + 1
        else:
            n *= ev(d, params)
    return n


def dim_list(dims, params):
    out = []
    for d in split_top(dims):
        if ':' in d:
            lo, hi = d.split(':')
            out.append((ev(lo, params), ev(hi, params)))
        else:
            out.append((1, ev(d, params)))
    return out


def ev(x, params):
    x = x.strip().upper()
    for k, v in params.items():
        x = re.sub(r'\b%s\b' % k, str(v), x)
    return int(eval(x))


TYPE_RE = re.compile(r'^(INTEGER|REAL|LOGICAL|CHARACTER|DOUBLE\s*PRECISION|COMPLEX)'
                     r'(\s*\*\s*\(?\s*[0-9]+\s*\)?)?\s+(.*)$', re.I)


def parse_units(path):
    """Yield (unit, {block: [(name, type, words)]})."""
    stmts = logical_lines(path)
    units = []
    cur = None
    for s in stmts:
        u = s.upper()
        m = re.match(r'^(?:(?:REAL|INTEGER|LOGICAL|CHARACTER\*?\d*)\s+)?'
                     r'(SUBROUTINE|FUNCTION|PROGRAM|BLOCK\s*DATA)\s*(\w*)', u)
        if m:
            cur = {'name': m.group(2) or m.group(1), 'stmts': []}
            units.append(cur)
            continue
        if cur is None:
            cur = {'name': '(main)', 'stmts': []}
            units.append(cur)
        cur['stmts'].append(s)
    for unit in units:
        types, dims, commons, params = {}, {}, defaultdict(list), {}
        implicit_dp = False
        for s in unit['stmts']:
            u = s.upper()
            if u.startswith('IMPLICIT') and 'DOUBLE' in u:
                implicit_dp = True
            m = re.match(r'^PARAMETER\s*\((.*)\)$', u)
            if m:
                for p in split_top(m.group(1)):
                    k, v = p.split('=')
                    try:
                        params[k.strip()] = ev(v, params)
                    except Exception:
                        pass
                continue
            if u.startswith('COMMON'):
                body = s[6:].strip()
                # /NAME/ list /NAME2/ list ...
                for blk, lst in re.findall(r'/\s*(\w*)\s*/([^/]*)', body):
                    for item in split_top(lst):
                        m2 = re.match(r'(\w+)\s*(\((.*)\))?$', item)
                        if not m2:
                            continue
                        nm = m2.group(1).upper()
                        commons[blk.upper()].append(nm)
                        if m2.group(3):
                            dims[nm] = m2.group(3)
                continue
            if u.startswith('DIMENSION'):
                for item in split_top(s[9:]):
                    m2 = re.match(r'(\w+)\s*\((.*)\)$', item)
                    if m2:
                        dims[m2.group(1).upper()] = m2.group(2)
                continue
            m = TYPE_RE.match(s)
            if m and not re.match(r'^\s*FUNCTION', m.group(3), re.I):
                t = m.group(1).upper().replace(' ', '')
                kind = (m.group(2) or '').replace(' ', '').strip('*()')
                rest = m.group(3)
                for item in split_top(rest):
                    m2 = re.match(r'(\w+)\s*(\*\s*\d+)?\s*(\((.*)\))?\s*(\*\s*\d+)?', item)
                    if not m2:
                        continue
                    nm = m2.group(1).upper()
                    k = kind
                    if m2.group(2):
                        k = m2.group(2).strip('* ')
                    if m2.group(5):
                        k = m2.group(5).strip('* ')
                    types[nm] = (t, k)
                    if m2.group(4):
                        dims[nm] = m2.group(4)
        layouts = {}
        for blk, names in commons.items():
            lay = []
            for nm in names:
                t, k = types.get(nm, (None, ''))
                if t is None:
                    if implicit_dp and nm[0] not in 'IJKLMNZ':
                        t, k = 'DOUBLEPRECISION', ''
                    else:
                        t = 'INTEGER' if nm[0] in 'IJKLMN' else 'REAL'
                if t == 'CHARACTER':
                    size = int(k or 1)
                    t = 'CHARACTER*%d' % size
                elif t == 'DOUBLEPRECISION' or k == '8':
                    size = 8
                elif k == '2':
                    size = 2
                elif k == '1':
                    size = 1
                else:
                    size = 4
                n = dims_words(dims[nm], params) if nm in dims else 1
                shape = tuple(dim_list(dims[nm], params)) if nm in dims else ()
                lay.append((nm, t + ('*' + k if k and t in ('REAL', 'INTEGER', 'LOGICAL') else ''), n, size, shape))
            layouts[blk] = lay
        yield unit['name'], layouts


def collect(srcdirs):
    blocks = defaultdict(lambda: defaultdict(list))   # blk -> layout_key -> [where]
    for d in srcdirs:
        for root, _, files in os.walk(d):
            for f in sorted(files):
                if not f.endswith(('.for', '.hdr')):
                    continue
                p = os.path.join(root, f)
                if f.endswith('.hdr'):
                    continue  # headers are INCLUDEd; their COMMONs appear via includers
                for unit, layouts in parse_units_with_includes(p):
                    for blk, lay in layouts.items():
                        key = tuple(lay)
                        blocks[blk][key].append('%s:%s' % (os.path.relpath(p, d), unit))
    return blocks


def parse_units_with_includes(path):
    """Expand INCLUDE 'x.hdr' textually, then parse."""
    text = []
    base = os.path.dirname(path)
    for raw in open(path, encoding='latin-1'):
        m = re.match(r"^\s+INCLUDE\s+'([^']+)'", raw, re.I)
        if m:
            inc = os.path.join(base, m.group(1))
            if os.path.exists(inc):
                text.extend(open(inc, encoding='latin-1').readlines())
                continue
        text.append(raw)
    tmp = path + '.__expanded__'
    try:
        with open(tmp, 'w', encoding='latin-1') as fh:
            fh.writelines(text)
        return list(parse_units(tmp))
    finally:
        os.remove(tmp)


def offsets(lay):
    out, off = [], 0
    for nm, t, n, size, shape in lay:
        out.append((off, nm, t, n))
        off += n * size
    return out, off


def main(argv):
    srcdirs = [a for a in argv if not a.startswith('--')] or [SRC]
    want = None
    if '--block' in argv:
        want = argv[argv.index('--block') + 1].upper()
        srcdirs = [a for a in srcdirs if a.upper() != want] or [SRC]
    blocks = collect(srcdirs)
    if '--json' in argv:
        import json
        canon = {}
        for blk, variants in blocks.items():
            # canonical layout = the one used by the most program units
            key = max(variants, key=lambda k: (len(variants[k]), offsets(k)[1]))
            canon[blk] = {'size': max(offsets(k)[1] for k in variants),
                          'members': [{'name': nm, 'type': t, 'n': n, 'bytes': sz,
                                       'shape': [list(x) for x in shape]}
                                      for nm, t, n, sz, shape in key],
                          'used_in': sorted({w for k in variants for w in variants[k]})}
        json.dump(canon, sys.stdout, indent=1, sort_keys=True)
        return
    if want:
        for key, where in blocks[want].items():
            offs, total = offsets(key)
            print('--- /%s/ %d bytes, used in %d units: %s' % (want, total, len(where), ', '.join(where[:8]) + (' ...' if len(where) > 8 else '')))
            for off, nm, t, n in offs:
                print('   @%6d  %-10s %-14s x%d' % (off, nm, t, n))
        return
    nclash = 0
    for blk in sorted(blocks):
        variants = blocks[blk]
        sizes = {offsets(k)[1] for k in variants}
        if len(variants) > 1:
            # same storage shape (offsets/types) but different names is the benign case
            shapes = {tuple((o, t, n) for o, _, t, n in offsets(k)[0]) for k in variants}
            kind = 'NAMES ONLY' if len(shapes) == 1 else 'LAYOUT'
            if kind == 'LAYOUT':
                nclash += 1
            print('/%s/: %d variants (%s)%s' % (blk, len(variants), kind,
                  '  SIZE MISMATCH %s' % sorted(sizes) if len(sizes) > 1 else ''))
    print('%d blocks, %d with layout differences' % (len(blocks), nclash))


if __name__ == '__main__':
    main(sys.argv[1:])
