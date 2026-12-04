#!/usr/bin/env python3
"""Write tests/libm_golden.json.gz: inputs and what V8's ieee754.cc, built
without FMA contraction (tools/v8math/build.sh, the oracle's math), returns
for them. tests/libm.test.mjs checks engine/libm.js against it bit for bit,
so the check runs anywhere node does, with no compiler.

    sh tools/v8math/build.sh && python3 tools/v8math/libm_golden.py [--n 2000]

Inputs are built from bit patterns (no platform math is used to make them):
the ranges the engine uses, the reduction edges of each function (multiples
of pi/2, |x| near 1, exp's overflow and underflow thresholds, pow near 1 and
with huge or integer exponents), subnormals and the special values.
"""
import argparse
import gzip
import json
import os
import random
import struct
import subprocess
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
R = os.path.join(ROOT, 'ref', 'v8math')
OUT = os.path.join(ROOT, 'tests', 'libm_golden.json.gz')

b2d = lambda h: struct.unpack('>d', struct.pack('>Q', h))[0]
d2b = lambda d: struct.unpack('>Q', struct.pack('>d', d))[0]

SPECIAL = [0.0, -0.0, 1.0, -1.0, 2.0, 0.5, -0.5, float('inf'), float('-inf'), float('nan'),
           5e-324, -5e-324, 2.2250738585072014e-308, 1.7976931348623157e308, -1.7976931348623157e308,
           3.141592653589793, 1.5707963267948966, 0.7853981633974483, -1.5707963267948966,
           2.356194490192345, 1e-300, 1e300, 709.782712893384, 709.79, -745.13, -745.14,
           0.9999999999999999, 1.0000000000000002, 1e-8, 1e-20, 823549.6656150633, 3294198.0,
           1e22, 1e100, 3.4e38, 0.3, 0.78125, 0.6744, 10.0, 0.1, 100.0, 1000.0]


def gen(n, seed=1):
    rng = random.Random(seed)
    u, sg = rng.uniform, lambda: rng.choice((-1.0, 1.0))
    bits = lambda: b2d(rng.getrandbits(64))
    near_k_pio2 = lambda: b2d(d2b(rng.randint(1, 10 ** 6) * 1.5707963267948966) + rng.randint(-3, 3)) * sg()
    near1 = lambda: sg() * b2d(d2b(1.0) - rng.randint(1, 1 << 40))
    tiny = lambda: sg() * 10.0 ** u(-20, -6)
    dom = {
        'sin': [lambda: u(-10, 10), near_k_pio2, tiny, lambda: sg() * 10.0 ** u(0, 20), bits],
        'cos': [lambda: u(-10, 10), near_k_pio2, tiny, lambda: sg() * 10.0 ** u(0, 20), bits],
        'tan': [lambda: u(-2, 2), near_k_pio2, tiny, lambda: sg() * 10.0 ** u(0, 20), bits],
        'asin': [lambda: u(-1, 1), near1, tiny, bits],
        'acos': [lambda: u(-1, 1), near1, tiny, bits],
        'atan': [lambda: u(-20, 20), lambda: sg() * 10.0 ** u(-30, 30), bits],
        'atan2': [lambda: u(-10, 10), lambda: sg() * 10.0 ** u(-40, 40), bits],
        'exp': [lambda: u(-30, 30), lambda: u(-750, 715), tiny, bits],
        'log': [lambda: u(0, 1e4), lambda: 10.0 ** u(-300, 300), lambda: 1 + u(-1e-5, 1e-5),
                lambda: b2d(rng.randint(1, (1 << 52) - 1)), bits],
        'log10': [lambda: u(0, 1e4), lambda: 10.0 ** u(-300, 300), lambda: 1 + u(-1e-5, 1e-5),
                  lambda: 10.0 ** rng.randint(-20, 20), bits],
        'pow': [lambda: u(0, 50), lambda: 10.0, lambda: sg() * u(0, 10), lambda: 1 + u(-1e-6, 1e-6),
                lambda: 10.0 ** u(-20, 20), bits],
    }
    ydom = [lambda: u(-8, 8), lambda: float(rng.randint(-40, 40)), lambda: u(-2000, 2000),
            lambda: sg() * 10.0 ** u(-5, 20), lambda: sg() * 2.0 ** u(31, 70), bits]
    cases = []
    for f, gs in dom.items():
        two = f in ('pow', 'atan2')
        for x in SPECIAL:
            for y in (SPECIAL if two else [0.0]):
                cases.append((f, x, y))
        for _ in range(n):
            x = rng.choice(gs)()
            y = (rng.choice(dom['atan2'][:2])() if f == 'atan2' else rng.choice(ydom)()) if two else 0.0
            cases.append((f, x, y))
    return cases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--n', type=int, default=2000)
    n = ap.parse_args().n
    exe = os.path.join(tempfile.mkdtemp(), 'run')
    subprocess.check_call(['clang', '-O2', '-ffp-contract=off', '-o', exe, os.path.join(ROOT, 'tools', 'v8math', 'run.c'),
                           os.path.join(R, 'ieee754.o'), os.path.join(R, 'shim.o'), '-lc++'])
    cases = gen(n)
    inp = ''.join('%s %016x %016x\n' % (f, d2b(x), d2b(y)) for f, x, y in cases)
    res = subprocess.run([exe], input=inp, capture_output=True, text=True, check=True).stdout.split()
    rows = [[f, '%016x' % d2b(x), '%016x' % d2b(y), r] for (f, x, y), r in zip(cases, res)]
    meta = {'about': "V8 src/base/ieee754.cc built with -ffp-contract=off (tools/v8math): [fn, x, y, result] as float64 bits",
            'generator': 'tools/v8math/libm_golden.py', 'cases': rows}
    with gzip.open(OUT, 'wt') as fh:
        json.dump(meta, fh, separators=(',', ':'))
    print('%s: %d cases (%.0f KB)' % (os.path.relpath(OUT, ROOT), len(rows), os.path.getsize(OUT) / 1024))


if __name__ == '__main__':
    main()
