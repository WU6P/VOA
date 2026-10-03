#!/usr/bin/env python3
"""Compare two state dumps (Fortran DUMPST vs JS engine/voacap.js).

Dumps are delta-encoded per checkpoint.  Both are streamed in lockstep;
at each checkpoint only variables that changed in either dump since the
previous checkpoint (plus ones already mismatching) are compared, so cost
is proportional to the deltas, not to the full state.

    python3 tools/statediff.py ref.dump js.dump [--rtol 0] [--atol 0]
                               [--all] [--max 20] [--ignore BLOCK.NAME,...]
Default tolerance is exact equality (use with the V8-math oracle, dbgv).
Exit 0 if every common checkpoint agrees.
"""
import argparse
import sys


def checkpoints(path):
    """Yield (tag, {key: value}) deltas."""
    tag, delta = None, {}
    with open(path) as fh:
        for line in fh:
            if line.startswith('# '):
                if tag is not None:
                    yield tag, delta
                tag, delta = line[2:].strip(), {}
                continue
            p = line.split()
            if len(p) == 4:
                delta[(p[0], p[1], int(p[2]))] = float(p[3].replace('D', 'E'))
    if tag is not None:
        yield tag, delta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref')
    ap.add_argument('got')
    ap.add_argument('--rtol', type=float, default=0.0)
    ap.add_argument('--atol', type=float, default=0.0)
    ap.add_argument('--all', action='store_true', help='continue past first bad checkpoint')
    ap.add_argument('--max', type=int, default=20)
    ap.add_argument('--ignore', default='')
    a = ap.parse_args()
    ignore = {tuple(x.strip().split('.')) for x in a.ignore.split(',') if x.strip()}
    sr, sg = {}, {}
    bad_now = set()
    worst = 0.0
    nbad = n = 0
    R, G = checkpoints(a.ref), checkpoints(a.got)
    nr = ng = 0
    while True:
        r = next(R, None)
        g = next(G, None)
        nr += r is not None
        ng += g is not None
        if r is None or g is None:
            break
        (tr, dr), (tg, dg) = r, g
        if tr != tg:
            print('checkpoint %d tag mismatch: ref "%s" vs got "%s"' % (n, tr, tg))
            return 2
        sr.update(dr)
        sg.update(dg)
        bad = []
        for key in set(dr) | set(dg) | bad_now:
            if key[:2] in ignore:
                continue
            x, y = sr.get(key, 0.0), sg.get(key, 0.0)
            if x != x or y != y:              # NaN: equal only to NaN (comparisons
                if x != x and y != y:         # with NaN are all false, so the
                    bad_now.discard(key)      # tolerance test below would pass it)
                    continue
                bad.append((key, x, y, float('inf')))
                bad_now.add(key)
                continue
            if x == y:
                bad_now.discard(key)
                continue
            d = abs(x - y)
            scale = max(abs(x), abs(y))
            if d > a.atol + a.rtol * scale:
                bad.append((key, x, y, d / scale if scale else d))
                bad_now.add(key)
            else:
                bad_now.discard(key)
                if scale:
                    worst = max(worst, d / scale)
        if bad:
            nbad += 1
            print('== checkpoint %d [%s]: %d differences' % (n, tr, len(bad)))
            for key, x, y, rel in sorted(bad)[:a.max]:
                print('   %-24s ref=%-24.17g got=%-24.17g rel=%.3g' % ('%s %s %d' % key, x, y, rel))
            if not a.all:
                return 1
        n += 1
    # count any trailing checkpoints
    nr += sum(1 for _ in R)
    ng += sum(1 for _ in G)
    print('%d checkpoints compared (ref %d, got %d); %d with differences; worst in-tolerance rel diff %.3g'
          % (n, nr, ng, nbad, worst))
    return 1 if nbad or nr != ng else 0


if __name__ == '__main__':
    sys.exit(main())
