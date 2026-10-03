#!/usr/bin/env python3
"""Line coverage of the ported Fortran under a fuzz corpus (gcov oracle).

    python3 tools/coverage.py run   [--p2p N] [--area N] [--inv N] [--seed S] [--reset]
    python3 tools/coverage.py report [--routine NAME] [--all]

`run` pushes random decks / .voa files through ref/out_cov/voacapl (built with
--coverage, -O0); the .gcda counters accumulate across runs.  `report` lists,
per ported routine, the executable lines no input has reached, so the fuzz
generators can be aimed at them (or the line explained: dead code, error
exits, unported features).
"""
import argparse
import concurrent.futures as cf
import glob
import gzip
import json
import os
import random
import subprocess
import sys
import tempfile
import re

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz  # noqa: E402
import fuzz_area  # noqa: E402
from oracle import run, run_area  # noqa: E402

ROOT = os.path.join(HERE, '..')
OUT = os.path.join(ROOT, 'ref', 'out_cov')
GCOV = os.environ.get('GCOV', 'gcov-16')
# Fortran files whose routines are ported (constcheck's map + area/output)
sys.path.insert(0, HERE)
from constcheck import MAP  # noqa: E402
EXTRA = ['voacapw/' + f for f in (
    'outlin.for', 'outtop.for', 'outbod.for', 'outpar.for', 'oution.for', 'ionplt.for', 'nommuf.for',
    'outmuf.for', 'outlay.for', 'outgph.for', 'setgph.for', 'gphbod.for', 'outant.for', 'outtab.for',
    'tabbod.for', 'outall.for', 'hfmufs.for', 'decred.for', 'listin.for', 'monitr.for', 'antcalc.for',
    'gain.for', 'hfarea.for', 'outarea.for', 'gridxy.for', 'areamap.for', 'readant.for', 'invcon.for',
    'txpwr.for', 'squeez.for', 'xlimit6.for')] + ['voa_lib/dazel1.for', 'voa_lib/pwrcut.for', 'voa_lib/chardeg.for']
PORTED = sorted(set(MAP) | set(EXTRA))


def run_corpus(a):
    rng = random.Random(a.seed)
    fuzz.RICH = True
    fuzz.CARDS = True
    samples = fuzz_area.SAMPLES + fuzz_area.DEFAULTS
    # random antennas too (perturbed samples, synthesised HFMUFES types,
    # features switched on): written into the oracle's antenna tree
    os.makedirs(os.path.join(fuzz.ANT_DST, 'fz'), exist_ok=True)
    rand = []
    for k in range(80):
        name = 'fz/cov%d_%03d' % (a.seed, k)
        txt = fuzz.random_antenna(rng, rng.choice(fuzz_area.SAMPLES + list(fuzz.SYNTH)))
        open(os.path.join(fuzz.ANT_DST, name), 'w', encoding='latin-1').write(txt)
        rand.append(name)
    samples = samples + rand
    decks = []
    for i in range(a.p2p):
        decks.append(fuzz.make_deck(rng, list(range(1, 31)) if i % 3 == 0 else [20, 30, 21, 22, 25],
                                    samples if i % 2 else None))
    voas = [fuzz_area.make_voa(rng, samples) for _ in range(a.area + a.inv)]

    def p2p(d):
        try:
            run('cov', d)
        except Exception:  # noqa: BLE001
            pass

    def area(i):
        try:
            run_area('cov', voas[i], 'cv%d_%d.voa' % (a.seed, i), None, i >= a.area)
        except Exception:  # noqa: BLE001
            pass
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        list(ex.map(p2p, decks))
        list(ex.map(area, range(len(voas))))
    print('ran %d decks, %d area, %d inverse' % (len(decks), a.area, a.inv))


def gcov_lines():
    """{source path: {line: count or None (not executable)}} for ported files."""
    tmp = tempfile.mkdtemp(prefix='gcov_')
    res = {}
    gcdas = glob.glob(os.path.join(OUT, '*.gcda'))
    subprocess.run([GCOV, '--json-format', '-o', OUT] + gcdas, cwd=tmp, capture_output=True)
    for jf in glob.glob(os.path.join(tmp, '*.gcov.json.gz')):
        j = json.load(gzip.open(jf))
        for f in j['files']:
            src = f['file']
            rel = '/'.join(src.split('/')[-2:])
            if rel not in PORTED:
                continue
            d = res.setdefault(rel, {'lines': {}, 'funcs': f.get('functions', [])})
            for ln in f['lines']:
                d['lines'][ln['line_number']] = d['lines'].get(ln['line_number'], 0) + ln['count']
    return res


def routine_of(funcs, line):
    for fn in funcs:
        if fn['start_line'] <= line <= fn['end_line']:
            return fn['name'].replace('_', '').upper() or fn['demangled_name']
    return '?'


def report(a):
    res = gcov_lines()
    src_root = os.path.join(ROOT, 'ref', 'build_r8')
    tot = hit = 0
    rows = []
    for rel in sorted(res):
        d = res[rel]
        text = open(os.path.join(src_root, rel), encoding='latin-1').read().split('\n')
        miss = sorted(ln for ln, c in d['lines'].items() if c == 0)
        tot += len(d['lines'])
        hit += len(d['lines']) - len(miss)
        by = {}
        for ln in miss:
            by.setdefault(routine_of(d['funcs'], ln), []).append(ln)
        for r, lns in by.items():
            if a.routine and a.routine.upper() != r:
                continue
            rows.append((rel, r, lns, text))
    print('ported lines executed: %d / %d (%.1f%%)' % (hit, tot, 100.0 * hit / max(tot, 1)))
    notes = json.load(open(os.path.join(HERE, 'coverage_notes.json')))
    msg = re.compile(r"write\s*\(\s*\*|\bstop\b|\bpause\b|^\s*\d*\s*format\s*\(", re.I)
    cats = {}
    for rel, r, lns, text in rows:
        for ln in lns:
            src = text[ln - 1]
            if r in notes:
                k = notes[r][0].split(':')[0]
            elif msg.search(src):
                k = 'console message / STOP'
            else:
                k = 'untested'
            cats[k] = cats.get(k, 0) + 1
    print('unexecuted lines by reason:')
    for k, n in sorted(cats.items(), key=lambda x: -x[1]):
        print('  %-28s %5d' % (k, n))
    if a.summary:
        return
    for rel, r, lns, text in sorted(rows, key=lambda x: -len(x[2])):
        print('\n%s %s: %d unexecuted' % (rel, r, len(lns)))
        for ln in lns[: (10 ** 6 if a.all else 12)]:
            print('  %5d  %s' % (ln, text[ln - 1].rstrip()[:100]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['run', 'report'])
    ap.add_argument('--p2p', type=int, default=300)
    ap.add_argument('--area', type=int, default=60)
    ap.add_argument('--inv', type=int, default=30)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--reset', action='store_true')
    ap.add_argument('--routine')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--summary', action='store_true')
    a = ap.parse_args()
    if a.cmd == 'run':
        if a.reset:
            for f in glob.glob(os.path.join(OUT, '*.gcda')):
                os.remove(f)
        run_corpus(a)
    else:
        report(a)


if __name__ == '__main__':
    main()
