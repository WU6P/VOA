#!/usr/bin/env python3
"""Differential fuzz of the distance/time plot outputs (HFMUFS2): the printed
voacapd.out / voacapt.out, the index file .idx and the direct-access binary
.dst, compared byte for byte against ref/out_plot (the r8 V8-math oracle
with record lengths widened for REAL*8; the shipped REAL*4 program uses
recl 108/96).

    python3 tools/fuzz_plot.py -n 40 --seed 1 [--kind distance|time|both]
"""
import argparse
import concurrent.futures as cf
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz  # noqa: E402

ROOT = os.path.join(HERE, '..')
EXE = os.path.join(ROOT, 'ref', 'out_plot', 'voacapl')
HOME = os.path.join(ROOT, 'ref', 'home_r8', 'itshfbc')


def oracle(deck, kind):
    d = tempfile.mkdtemp(prefix='plot_')
    try:
        open(os.path.join(d, 'voacapx.dat'), 'w').write(deck)
        name = 'voacapd' if kind == 'distance' else 'voacapt'
        p = subprocess.run([EXE, '-s', '--run-dir=' + d, HOME, 'voacapx.dat', name + '.out'],
                           cwd=d, capture_output=True, text=True, timeout=1200)
        rd = lambda f, mode='r': (open(os.path.join(d, f), mode).read() if os.path.exists(os.path.join(d, f)) else None)
        return {'out': rd(name + '.out'), 'idx': rd(name + '.idx'), 'dst': rd(name + '.dst', 'rb'), 'rc': p.returncode,
                'err': p.stderr[-400:]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


JS = r"""
import { runDeck } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
import fs from 'node:fs';
const [deckPath, kind, outPath] = process.argv.slice(2);
const r = runDeck(fs.readFileSync(deckPath, 'utf8'), { data: loadData(), plot: kind });
fs.writeFileSync(outPath + '.dst', r.plot ? r.plot.dst : new Uint8Array());
fs.writeFileSync(outPath + '.json', JSON.stringify({ out: r.out, idx: r.plot ? r.plot.idx : null, stopped: r.stopped, crashed: r.crashed }));
"""


def js(deck, kind):
    d = tempfile.mkdtemp(prefix='plotjs_')
    try:
        dp = os.path.join(d, 'deck.dat')
        open(dp, 'w').write(deck)
        sp = os.path.join(HERE, '_plotjs.mjs')
        if not os.path.exists(sp):
            open(sp, 'w').write(JS)
        p = subprocess.run(['node', sp, dp, kind, os.path.join(d, 'r')], capture_output=True, text=True, timeout=1200)
        if p.returncode:
            return {'error': p.stderr[-600:]}
        r = json.load(open(os.path.join(d, 'r.json')))
        r['dst'] = open(os.path.join(d, 'r.dst'), 'rb').read()
        return r
    finally:
        shutil.rmtree(d, ignore_errors=True)


def first_dst_diff(a, b, recl):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            rec, off = divmod(i, recl)
            return 'record %d byte %d (len %d vs %d)' % (rec + 1, off, len(a), len(b))
    return 'length %d vs %d' % (len(a), len(b))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=30)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--kind', default='both')
    ap.add_argument('--stop', type=int, default=0)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    fuzz.RICH = True
    kinds = ['distance', 'time'] if a.kind == 'both' else [a.kind]
    cases = []
    for i in range(a.n):
        deck = fuzz.make_deck(rng, [30, 30, 20, 21, 22, 25])
        cases.append((deck, kinds[i % len(kinds)]))
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        refs = list(ex.map(lambda c: oracle(*c), cases))
    stats, bad = {}, 0
    for i, ((deck, kind), r) in enumerate(zip(cases, refs)):
        g = js(deck, kind)
        recl = 212 if kind == 'distance' else 188
        if 'error' in g:
            k = 'js-error'
        elif r['out'] is None:
            k = 'oracle-no-output'
        else:
            diffs = []
            if (r['out'] or '') != (g['out'] or ''):
                diffs.append('out')
            if (r['idx'] or '') != (g['idx'] or ''):
                diffs.append('idx')
            if (r['dst'] or b'') != (g['dst'] or b''):
                diffs.append('dst ' + first_dst_diff(r['dst'] or b'', g['dst'] or b'', recl))
            k = 'identical' if not diffs else kind + ' differs: ' + '; '.join(diffs)
        stats[k.split(':')[0]] = stats.get(k.split(':')[0], 0) + 1
        if k != 'identical':
            bad += 1
            kp = os.path.join(ROOT, 'ref', 'fuzz_fail', 'plot_%d_%03d_%s.dat' % (a.seed, i, kind))
            open(kp, 'w').write(deck)
            print('%s case %d -> %s' % (k, i, kp))
            if 'error' in g:
                print('   ', g['error'][-300:])
            if a.stop and bad >= a.stop:
                break
    print(json.dumps(stats, indent=1))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
