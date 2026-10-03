#!/usr/bin/env python3
"""Differential test of batch mode (voacapl ... batch): classic 'B'
(voacapw.asc + voacap.cir) and special 'S' (one deck, one circuit per
EXECUTE), comparing the appended output file voacapb.out byte for byte.

voacapl cuts the run directory at 50 characters when it builds batch paths
(lcount(run_directory,50)), so the oracle runs in a short /tmp directory.

    python3 tools/fuzz_batch.py -n 20 --seed 1 [--mode B|S|both]
"""
import argparse
import concurrent.futures as cf
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz  # noqa: E402

ROOT = os.path.join(HERE, '..')
EXE = os.path.join(ROOT, 'ref', 'out_r8v', 'voacapl')
HOME = os.path.join(ROOT, 'ref', 'home_r8', 'itshfbc')
SAMPLE_ASC = open(os.path.join(HOME, 'run', 'voacapw.asc'), encoding='latin-1').read()


def oracle(case):
    d = tempfile.mkdtemp(prefix='vb', dir='/tmp')
    try:
        if case['mode'] == 'B':
            open(os.path.join(d, 'voacapw.asc'), 'w').write(case['asc'])
            open(os.path.join(d, 'voacap.cir'), 'w').write(case['cir'])
            args = ['batch']
        else:
            open(os.path.join(d, 'mybatch.dat'), 'w').write(case['deck'])
            args = ['batch', 'mybatch.dat']
        p = subprocess.run([EXE, '-s', '--run-dir=' + d, HOME] + args, cwd=d, capture_output=True, text=True, timeout=1800)
        f = os.path.join(d, 'voacapb.out')
        return {'out': open(f, encoding='latin-1').read() if os.path.exists(f) else None, 'rc': p.returncode,
                'stdout': p.stdout[-300:]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


JS = r"""
import { runBatch } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
import fs from 'node:fs';
const c = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const r = runBatch(c, { data: loadData() });
process.stdout.write(JSON.stringify({ out: r.out, n: r.decks.length, stopped: r.stopped, crashed: r.crashed }));
"""


def js(case):
    sp = os.path.join(HERE, '_batchjs.mjs')
    open(sp, 'w').write(JS)
    fd, path = tempfile.mkstemp(suffix='.json')
    os.write(fd, json.dumps(case).encode())
    os.close(fd)
    try:
        p = subprocess.run(['node', sp, path], capture_output=True, text=True, timeout=1800)
        if p.returncode:
            return {'error': p.stderr[-600:]}
        return json.loads(p.stdout)
    finally:
        os.remove(path)


def dm(v, ll):
    a = abs(v)
    d = int(a)
    m = int(round((a - d) * 60)) % 60
    return d, ('NS' if ll == 0 else 'EW')[v < 0], m


def make_cir(rng, n):
    L = [' List of CIRCUITS for VOACAP BATCH processing']
    ants = ['default /isotrope', 'default /swwhip.voa', 'default /const17.voa', 'samples /sample.11',
            'samples /sample.23', 'samples /sample.34']
    for _ in range(n):
        t = (rng.uniform(-70, 70), rng.uniform(-179, 179))
        r = (rng.uniform(-70, 70), rng.uniform(-179, 179))
        if rng.random() < 0.1:
            r = (50.50, 8.13)                                  # benchmark site #01
        tn = 'TX %d' % rng.randint(1, 999)
        rn = '#01 BENCH' if r == (50.50, 8.13) else 'RX %d' % rng.randint(1, 999)
        a, b = dm(t[0], 0), dm(t[1], 1)
        c, e = dm(r[0], 0), dm(r[1], 1)
        L.append(' %-20s %2d%s%02d %3d%s%02d<>%-20s %2d%s%02d %3d%s%02d%s' % (
            tn, a[0], a[1], a[2], b[0], b[1], b[2], rn, c[0], c[1], c[2], e[0], e[1], e[2],
            'L' if rng.random() < 0.1 else ' '))
        k = rng.choice([1, 1, 2, 3])
        bands = [(2, 30)] if k == 1 else ([(2, 10), (11, 30)] if k == 2 else [(2, 9), (10, 19), (20, 30)])
        for lo, hi in bands:
            dname, fname = rng.choice(ants).split('/')
            L.append('%5d%5d  %-8s %-12s%10.3f%10.3f%10.3f' % (lo, hi, dname.strip(), fname, rng.choice([0., 15., 10.]),
                                                             rng.choice([0., 45., 270.]), rng.choice([0.1, 1.0, 250.])))
    return '\n'.join(L) + '\n'


def make_asc(rng):
    L = SAMPLE_ASC.replace('\r', '').split('\n')
    meth = rng.choice([30, 30, 20, 21, 22, 23, 25, 28])
    L[0] = '%2d %s' % (meth, L[0][3:])
    L[2] = ''.join('%7.2f' % m for m in ([float(rng.randint(1, 12))] + [0.0] * 9))
    L[3] = ''.join('%7d' % s for s in ([rng.choice([0, 50, 100, 150])] + [0] * 9))
    return '\n'.join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=16)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--mode', default='both')
    a = ap.parse_args()
    rng = random.Random(a.seed)
    fuzz.RICH = True
    cases = []
    for i in range(a.n):
        mode = ['B', 'S'][i % 2] if a.mode == 'both' else a.mode
        if mode == 'B':
            cases.append({'mode': 'B', 'asc': make_asc(rng), 'cir': make_cir(rng, rng.randint(1, 4))})
        else:
            deck = fuzz.make_deck(rng, [30, 20, 21, 22, 25])
            body = deck.replace('EXECUTE\nQUIT\n', '')
            extra = ''.join('CIRCUIT   %5.2fN%9.2fE%9.2fS%9.2fW  S     0\nSUNSPOT   %5.0f\nEXECUTE\n'
                            % (rng.uniform(0, 60), rng.uniform(0, 170), rng.uniform(0, 60), rng.uniform(0, 170),
                               rng.choice([0, 80, 160])) for _ in range(rng.randint(1, 3)))
            cases.append({'mode': 'S', 'deck': body + 'EXECUTE\n' + extra + 'QUIT\n'})
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        refs = list(ex.map(oracle, cases))
    stats, bad = {}, 0
    for i, (c, r) in enumerate(zip(cases, refs)):
        g = js(c)
        if 'error' in g:
            k = 'js-error'
            print(g['error'][-300:])
        elif r['out'] is None:
            k = 'oracle-no-output'
        elif r['out'] == g['out']:
            k = 'identical'
        else:
            k = 'differs'
            A, B = r['out'].split('\n'), g['out'].split('\n')
            for j in range(max(len(A), len(B))):
                x = A[j] if j < len(A) else '<EOF>'
                y = B[j] if j < len(B) else '<EOF>'
                if x != y:
                    print('case %d (%s) line %d of %d/%d:\n  ref %r\n  js  %r' % (i, c['mode'], j + 1, len(A), len(B), x[:110], y[:110]))
                    break
        stats[k] = stats.get(k, 0) + 1
        if k != 'identical':
            bad += 1
            open(os.path.join(ROOT, 'ref', 'fuzz_fail', 'batch_%d_%02d.json' % (a.seed, i)), 'w').write(json.dumps(c))
    print(json.dumps(stats, indent=1))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
