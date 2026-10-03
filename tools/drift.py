#!/usr/bin/env python3
"""How far is the shipped (REAL*4) voacapl from the float64 program this
port reproduces?  Runs the same inputs through ref/out_r4 (as shipped) and
ref/out_r8v (the float64 build the JS matches bit for bit) and compares the
printed numbers cell by cell.

  p2p   METHOD 30 voacapx.out: every hour x frequency cell of every row
  area  .vg1 grid files: every point x column

    python3 tools/drift.py -n 200 --area 60 --seed 1 [--md DRIFT.md]
"""
import argparse
import concurrent.futures as cf
import json
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz  # noqa: E402
import fuzz_area  # noqa: E402
import oracle  # noqa: E402

ROWS = ['FREQ', 'MODE', 'TANGLE', 'DELAY', 'V HITE', 'MUFday', 'LOSS', 'DBU', 'S DBW', 'N DBW', 'SNR', 'RPWRG',
        'REL', 'MPROB', 'S PRB', 'SIG LW', 'SIG UP', 'TGAIN', 'RGAIN', 'SNRxx']
# what a user would call a visible difference, per quantity
VISIBLE = {'REL': 0.01, 'SNR': 1, 'SNRxx': 1, 'S DBW': 1, 'DBU': 1, 'MUFday': 0.01, 'FREQ': 0.1, 'LOSS': 1,
           'TANGLE': 0.1, 'S PRB': 0.01, 'MPROB': 0.01}
VG_COLS = ['MUF', 'MODE', 'ANGLE', 'DELAY', 'VHITE', 'MUFda', 'LOSS', 'DBU', 'SDBW', 'NDBW', 'SNR', 'RPWRG', 'REL',
           'MPROB', 'SPROB', 'TGAIN', 'RGAIN', 'SNRxx', 'DU', 'DL', 'SIGLW', 'SIGUP', 'PWRCT', 'ANGLER']
VG_VISIBLE = {'REL': 0.01, 'SNR': 1, 'SNRxx': 1, 'SDBW': 1, 'DBU': 1, 'MUF': 0.1, 'MUFda': 0.01, 'LOSS': 1,
              'SPROB': 0.01}


def num(s):
    """(value, unit of the last printed digit) or the stripped string"""
    t = s.strip()
    try:
        v = float(t)
    except ValueError:
        return t
    return (v, 10.0 ** -(len(t) - t.index('.') - 1) if '.' in t else 1.0)


def p2p_cells(text):
    """{(block, row, col): value} for METHOD-30 style tables."""
    cells, blk = {}, -1
    for ln in text.split('\n'):
        if len(ln) < 68:
            continue
        ln = ln.ljust(73)
        lab = ln[67:73].strip()
        if lab == 'FREQ' and ln[6:11].strip():
            blk += 1
        if blk < 0 or lab not in ROWS:
            continue
        for k in range(12):
            v = ln[6 + 5 * k:11 + 5 * k]
            if v.strip() and v.strip() != '-':
                cells[(blk, lab, k)] = num(v)
    return cells


def vg_cells(text):
    cells = {}
    for ln in (text or '').split('\n')[3:]:
        if len(ln) != 26 + 6 * 24 or not re.match(r'^[ \d]{3}[ \d]{3} ', ln):
            continue                            # only nf = 1 grid rows
        key = ln[:6]
        for k, name in enumerate(VG_COLS):
            v = ln[26 + 6 * k:32 + 6 * k]
            if v:
                cells[(key, name)] = num(v)
    return cells


class Stat:
    """per row/column: cells, cells that print differently, cells more than
    one unit of the last printed digit apart, and the largest difference"""
    def __init__(self):
        self.n = self.diff = self.beyond = 0
        self.dmax = 0.0
        self.unit = None

    def add(self, a, b, _vis=None):
        self.n += 1
        if a == b:
            return
        self.diff += 1
        if isinstance(a, tuple) and isinstance(b, tuple):
            d, u = abs(a[0] - b[0]), max(a[1], b[1])
            self.unit = u
            if d > u * 1.0001:
                self.beyond += 1
            self.dmax = max(self.dmax, d)
        else:                                   # MODE text changed
            self.beyond += 1
            self.dmax = math.inf

    def row(self, name, _vis=None):
        return '| %s | %d | %.3f%% | %d | %s |' % (
            name, self.n, 100. * self.diff / max(1, self.n), self.beyond,
            'mode change' if self.dmax == math.inf else '%g' % self.dmax)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=200)
    ap.add_argument('--area', type=int, default=60)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--md', default=None)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    decks = [fuzz.make_deck(rng, [30]) for _ in range(a.n)]
    voas = []
    for _ in range(a.area):
        v = fuzz_area.make_voa(rng, fuzz_area.DEFAULTS)
        v = re.sub(r'Gridsize :\s*\d+', 'Gridsize :%5d' % rng.choice([9, 11, 13]), v)
        voas.append(re.sub(r'Method   :\s*\d+', 'Method   :%5d' % 30, v))
    run = lambda var, d: fuzz._safe(oracle.run, var, d, None, True)
    runa = lambda var, v: fuzz._safe(oracle.run_area, var, v)
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        r4 = list(ex.map(lambda d: run('r4', d), decks))
        r8 = list(ex.map(lambda d: run('r8v', d), decks))
        a4 = list(ex.map(lambda v: runa('r4', v), voas))
        a8 = list(ex.map(lambda v: runa('r8v', v), voas))
    st, ident, nd = {}, 0, 0
    for x, y in zip(r4, r8):
        if isinstance(x, Exception) or isinstance(y, Exception) or not x['out'] or not y['out']:
            continue
        nd += 1
        ident += x['out'] == y['out']
        c4, c8 = p2p_cells(x['out']), p2p_cells(y['out'])
        for key in c8:
            if key in c4:
                st.setdefault(key[1], Stat()).add(c4[key], c8[key], VISIBLE.get(key[1]))
    sa, aid, na, npts = {}, 0, 0, 0
    for x, y in zip(a4, a8):
        if isinstance(x, Exception) or isinstance(y, Exception):
            continue
        for (_, t4), (_, t8) in zip(x['vg'], y['vg']):
            if t4 is None or t8 is None:
                continue
            na += 1
            aid += t4 == t8
            c4, c8 = vg_cells(t4), vg_cells(t8)
            npts += len({k[0] for k in c8})
            for key in c8:
                if key in c4:
                    sa.setdefault(key[1], Stat()).add(c4[key], c8[key], VG_VISIBLE.get(key[1]))
    L = ['# Shipped VOACAP (REAL*4) vs this port (float64)', '',
         'Same inputs through `ref/out_r4` (voacapl as built by its makefile, REAL*4)',
         'and `ref/out_r8v` (the float64 build the JS reproduces bit for bit).',
         'Seed %d: %d METHOD 30 decks and %d METHOD 30 area files; see tools/drift.py.' % (a.seed, a.n, a.area), '',
         '**Point to point:** %d of %d voacapx.out files byte-identical.' % (ident, nd), '',
         '| row | cells | prints differently | > 1 last-digit unit apart | max Δ |',
         '|---|---:|---:|---:|---:|']
    for r in ROWS:
        if r in st:
            L.append(st[r].row(r, VISIBLE.get(r)))
    L += ['', '**Area:** %d of %d .vg files byte-identical, %d grid points.' % (aid, na, npts), '',
          '| column | cells | prints differently | > 1 last-digit unit apart | max Δ |',
          '|---|---:|---:|---:|---:|']
    for c in VG_COLS:
        if c in sa:
            L.append(sa[c].row(c, VG_VISIBLE.get(c)))
    L += ['', 'A cell counts as "> 1 last-digit unit apart" when the two printed values differ by more '
          'than one unit of their last decimal (a rounding flip is exactly one unit); a changed MODE always counts.']
    txt = '\n'.join(L) + '\n'
    print(txt)
    if a.md:
        open(a.md, 'w').write(txt)
    summary = {'p2p_identical': [ident, nd], 'area_identical': [aid, na],
               'p2p': {k: [v.n, v.diff, v.beyond] for k, v in st.items()},
               'area': {k: [v.n, v.diff, v.beyond] for k, v in sa.items()}}
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
