#!/usr/bin/env python3
"""Compare two state dumps (Fortran DUMPST vs JS engine/voacap.js).

Replays the delta-encoded dumps to full state at each checkpoint and
reports variables whose values differ beyond tolerance.

    python3 tools/statediff.py ref.dump js.dump [--rtol 1e-9] [--atol 1e-12]
                               [--all] [--max 20] [--ignore BLOCK.NAME,...]
Exit 0 if every common checkpoint agrees.
"""
import argparse
import sys


def read(path):
    cps = []          # [(tag, {key: value})]  key = 'BLOCK NAME idx'
    state = {}
    tag = None
    with open(path) as fh:
        for line in fh:
            line = line.rstrip('\n')
            if line.startswith('# '):
                if tag is not None:
                    cps.append((tag, dict(state)))
                tag = line[2:].strip()
                continue
            if not line.strip():
                continue
            b, n, i, v = line.split()
            state['%s %s %s' % (b, n, i)] = float(v.replace('D', 'E'))
    if tag is not None:
        cps.append((tag, dict(state)))
    return cps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref')
    ap.add_argument('got')
    ap.add_argument('--rtol', type=float, default=1e-9)
    ap.add_argument('--atol', type=float, default=1e-12)
    ap.add_argument('--all', action='store_true', help='continue past first bad checkpoint')
    ap.add_argument('--max', type=int, default=20)
    ap.add_argument('--ignore', default='')
    a = ap.parse_args()
    ignore = {x.strip() for x in a.ignore.split(',') if x.strip()}
    R, G = read(a.ref), read(a.got)
    n = min(len(R), len(G))
    worst = 0.0
    nbad = 0
    for k in range(n):
        (tr, sr), (tg, sg) = R[k], G[k]
        if tr != tg:
            print('checkpoint %d tag mismatch: ref "%s" vs got "%s"' % (k, tr, tg))
            return 2
        bad = []
        for key in sorted(set(sr) | set(sg)):
            if ' '.join(key.split()[:2]).replace(' ', '.') in ignore:
                continue
            x, y = sr.get(key, 0.0), sg.get(key, 0.0)
            if x == y:
                continue
            d = abs(x - y)
            scale = max(abs(x), abs(y))
            if d > a.atol + a.rtol * scale:
                bad.append((key, x, y, d / scale if scale else d))
            elif scale:
                worst = max(worst, d / scale)
        if bad:
            nbad += 1
            print('== checkpoint %d [%s]: %d differences' % (k, tr, len(bad)))
            for key, x, y, r in bad[:a.max]:
                print('   %-24s ref=%-24.17g got=%-24.17g rel=%.3g' % (key, x, y, r))
            if not a.all:
                return 1
    print('%d checkpoints compared (ref %d, got %d); %d with differences; worst in-tolerance rel diff %.3g'
          % (n, len(R), len(G), nbad, worst))
    return 1 if nbad else 0


if __name__ == '__main__':
    sys.exit(main())
