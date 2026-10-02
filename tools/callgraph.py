#!/usr/bin/env python3
"""Transitive call graph (CALL statements + function references) from a root unit.
    python3 tools/callgraph.py HFMUFS [--exclude OUTLIN,OUTTAB]
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from commons import logical_lines, SRC

units = {}          # NAME -> (file, [stmts])
for root, _, files in os.walk(SRC):
    for f in files:
        if not f.endswith('.for'):
            continue
        p = os.path.join(root, f)
        cur = None
        for s in logical_lines(p):
            m = re.match(r'^(?:(?:REAL|INTEGER|LOGICAL|DOUBLE\s*PRECISION|CHARACTER\*?\d*)\s+)?'
                         r'(SUBROUTINE|FUNCTION|PROGRAM)\s+(\w+)', s, re.I)
            if m:
                cur = m.group(2).upper()
                units[cur] = (os.path.relpath(p, SRC), [])
                continue
            if cur:
                units[cur][1].append(s)

def callees(name):
    out = set()
    for s in units[name][1]:
        for m in re.finditer(r'\bCALL\s+(\w+)', s, re.I):
            out.add(m.group(1).upper())
        for m in re.finditer(r'\b(\w+)\s*\(', s):
            n = m.group(1).upper()
            if n in units and n != name:
                out.add(n)
    return out

root = sys.argv[1].upper()
excl = set()
if '--exclude' in sys.argv:
    excl = set(sys.argv[sys.argv.index('--exclude') + 1].upper().split(','))
seen, order, stack = set(), [], [root]
while stack:
    n = stack.pop()
    if n in seen or n in excl:
        continue
    seen.add(n)
    order.append(n)
    if n in units:
        stack.extend(sorted(callees(n) - seen, reverse=True))
lines = 0
for n in order:
    if n in units:
        f, st = units[n]
        lines += len(st)
        print('%-10s %-28s %4d stmts  -> %s' % (n, f, len(st), ' '.join(sorted(c for c in callees(n) if c not in excl))))
    else:
        print('%-10s (external/intrinsic)' % n)
print('%d units, %d statements' % (len([n for n in order if n in units]), lines))
