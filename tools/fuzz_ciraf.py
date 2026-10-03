#!/usr/bin/env python3
"""Differential fuzz of S/I output (METHOD > 200, the .si file on unit 18) and
CIRAF test points (ZONES card in a deck, 'Zones    :' in an area file).

rdCIRAF opens run_dir(1:n-3)//'database/cirafp.911', so every oracle run uses
voacapl's default layout: T/run is the run directory, T/database its sibling.
voacapl does not ship database/cirafp.max, and the PAUSE that follows its
failed OPEN ends a run whose stdin is at EOF ('stop').  'go' adds a dummy
cirafp.max (its contents are never used), which is what typing "go" at the
PAUSE does; the JS takes that as opts.cirafGo.

    python3 tools/fuzz_ciraf.py -n 60 --seed 1 [--kind si|zones|area|all]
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
import fuzz_area  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..'))
EXE = os.path.join(ROOT, 'ref', 'out_r8v', 'voacapl')
HOME = os.path.join(ROOT, 'ref', 'home_r8', 'itshfbc')
DB = os.path.join(HOME, 'database')


def database(go):
    """ref/ciraf_db_{stop,go}: links to the real database (+ a dummy cirafp.max)."""
    d = os.path.join(ROOT, 'ref', 'ciraf_db_' + ('go' if go else 'stop'))
    if not os.path.isdir(d):
        os.makedirs(d)
        for f in os.listdir(DB):
            os.symlink(os.path.join(DB, f), os.path.join(d, f))
        if go:
            with open(os.path.join(d, 'cirafp.max'), 'w') as fh:
                fh.write(''.join('%4d10N020E\n' % z for z in range(1, 86) for _ in range(2)))
    return d


def oracle(case):
    t = tempfile.mkdtemp(prefix='ci', dir='/tmp')     # S/I opens run_dir cut at 50 chars
    run = os.path.join(t, 'run')
    os.mkdir(run)
    os.symlink(database(case['go']), os.path.join(t, 'database'))
    try:
        if case['kind'] == 'abatch':
            for name, text in case['files'].items():
                open(os.path.join(run, name), 'w', encoding='latin-1').write(text)
            open(os.path.join(run, 'voaareaw.cir'), 'w').write(case['cir'])
            args = ['area', 'calc', 'voaareaw.cir']
        elif case['kind'] in ('area', 'model'):
            open(os.path.join(run, 'fz.voa'), 'w', encoding='latin-1').write(case['voa'])
            if case.get('areafreq') is not None:
                open(os.path.join(run, 'areafreq.dat'), 'w').write(case['areafreq'])
            args = ['area', case.get('meth', 'calc'), 'fz.voa']
        else:
            open(os.path.join(run, 'x.dat'), 'w').write(case['deck'])
            args = ['x.dat', 'x.out']
        p = subprocess.run([EXE, '-s', '--run-dir=' + run, HOME] + args, cwd=run, capture_output=True, text=True,
                           timeout=1800, stdin=subprocess.DEVNULL)
        rd = lambda f: (open(os.path.join(run, f), encoding='latin-1').read()
                        if os.path.exists(os.path.join(run, f)) else None)
        r = {'rc': p.returncode, 'stderr': p.stderr[-300:]}
        if case['kind'] == 'abatch':
            r['vgs'] = {f: rd(f) for f in sorted(os.listdir(run)) if '.vg' in f}
        elif case['kind'] in ('area', 'model'):
            r['decks'] = [rd('voaareax.da%d' % k) for k in range(1, 26) if rd('voaareax.da%d' % k) is not None]
            r['vg'] = [rd('fz.vg%d' % k) for k in range(1, len(r['decks']) + 1)]
        else:
            r['out'], r['si'] = rd('x.out'), rd('x.si')
        return r
    finally:
        shutil.rmtree(t, ignore_errors=True)


JS = r"""
import { runDeck, runArea, runAreaBatch } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
import fs from 'node:fs';
const c = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const data = loadData();
const fzDir = new URL('../ref/home_r8/itshfbc/antennas/fz/', import.meta.url);
const extra = {};
if (fs.existsSync(fzDir)) for (const f of fs.readdirSync(fzDir)) extra['fz/' + f] = fs.readFileSync(new URL(f, fzDir), 'latin1');
const opts = { data: { ...data, antennas: { ...data.antennas, ...extra } }, cirafGo: c.go };
let r;
if (c.kind === 'abatch') {
  const b = runAreaBatch(c.cir, c.files, opts);
  const vgs = {};
  for (const run of b.runs) for (const v of run.vg) if (v.text !== null) vgs[v.name] = v.text;
  r = { vgs, stopped: b.stopped, crashed: b.crashed, ub: b.ub };
} else if (c.kind === 'area' || c.kind === 'model') {
  const a = runArea(c.voa, 'fz.voa', { ...opts, meth: (c.meth || 'calc')[0], areafreq: c.areafreq ?? null });
  r = { decks: a.decks, vg: a.vg.map((v) => v.text), stopped: a.stopped, crashed: a.crashed, ub: a.ub };
} else {
  const d = runDeck(c.deck, opts);
  r = { out: d.out, si: d.si, stopped: d.stopped, crashed: d.crashed, ub: d.ub };
}
process.stdout.write(JSON.stringify(r));
"""


def js(case):
    sp = os.path.join(HERE, '_cirafjs.mjs')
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


def zone_item(rng):
    r = rng.random()
    z = rng.randint(1, 85)
    if r < 0.3:
        return str(z)
    if r < 0.6:
        return str(z) + rng.choice(['NE', 'NW', 'SE', 'SW', 'N', 'S', 'E', 'W'])
    if r < 0.75:
        a = rng.randint(1, 84)
        return '%d-%d' % (a, min(85, a + rng.randint(1, 3)))
    # the rest probe the error paths and odd spellings
    return rng.choice(['%d-%d' % (z, z), '%d-%d' % (z + 2, z), '0%d' % (z % 10), '123', ' %d' % z, '%dne' % z,
                       '%dNEW' % z, '', 'NE', '-%d' % (z % 9 + 1), '%d-' % z, '%d--%d' % (z, z + 1), '1-5-9',
                       '%dX' % z, 'N%d' % z, '%d-%dN' % (z, z + 1), '%d-123' % z, '9-12', '7-9'])


def zone_string(rng):
    items = [zone_item(rng) for _ in range(rng.choice([1, 1, 2, 3]))]
    s = ','.join(items)
    if rng.random() < 0.05:
        s = ',' + s
    if rng.random() < 0.05:
        s = s + ','
    return s[:30]


def make_case(rng, kind, go):
    if kind == 'si':
        deck = fuzz.make_deck(rng, [30, 30, 20, 21, 22, 25, 23, 9, 1, 2, 3, 4, 16])
        L = deck.split('\n')
        k = next(i for i, l in enumerate(L) if l.startswith('METHOD'))
        L[k] = 'METHOD    %5d%s' % (int(L[k][10:15]) + 200, L[k][15:])
        return {'kind': 'si', 'go': go, 'deck': '\n'.join(L)}
    if kind == 'zones':
        deck = fuzz.make_deck(rng, [30, 30, 20, 21, 22, 25])
        L = deck.split('\n')
        k = next(i for i, l in enumerate(L) if l.startswith('METHOD'))
        if rng.random() < 0.9:
            L[k] = 'METHOD    %5d%s' % (int(L[k][10:15]) + 100, L[k][15:])
        L.insert(k + 1, 'ZONES     ' + zone_string(rng))
        return {'kind': 'zones', 'go': go, 'deck': '\n'.join(L)}
    if kind == 'abatch':                            # voaareaw.cir: several .voa in one process
        files = {}
        for k in range(rng.choice([1, 2, 2, 3])):
            v = fuzz_area.make_voa(rng, fuzz_area.DEFAULTS)
            if rng.random() < 0.2:
                v = v.replace('Method   :', 'Zones    :%s\r\nMethod   :' % zone_string(rng), 1)
            files['ab%d%s.voa' % (k, rng.choice(['', 'x', 'long_name']))] = v
        return {'kind': 'abatch', 'go': go, 'files': files, 'cir': ''.join(n + '\n' for n in files)}
    voa = fuzz_area.make_voa(rng, fuzz_area.DEFAULTS)
    if kind == 'area':
        voa = voa.replace('Method   :', 'Zones    :%s\r\nMethod   :' % zone_string(rng), 1)
        return {'kind': 'area', 'go': go, 'voa': voa}
    # AREAMAP's other models, map-only, areafreq.dat
    model = rng.choice(['ICEPAC', 'ICEPAC', 'REC533', 'REC533', 'VOACAP', 'IONCAP', 'voacap'])
    L = voa.split('\r\n')
    L[0] = 'Model    :' + model
    for i, l in enumerate(L):
        if l.startswith('System   :') and model == 'REC533' and rng.random() < 0.8:
            L[i] = 'System   :%5d%10.3f%5d%5d%10d' % (rng.choice([1, 3, 145, 155]), rng.choice([0.1, 3.0]),
                                                    rng.choice([50, 90]), rng.choice([10, 48, 73]),
                                                    rng.choice([0, 3000, 2700]))
        if l.startswith('Freqs    :') and rng.random() < 0.3:
            L[i] = 'Freqs    :' + ''.join('%7.3f' % f for f in [0.0 if rng.random() < 0.7 else 0.4] + [0.0] * 8)
            L[i] = L[i][:10] + '%7.3f' % rng.choice([0.0, 0.4, 0.5]) + L[i][17:]
    if rng.random() < 0.15:
        L.insert(len(L) - 3, 'Qindexs  :' + ''.join('%7d' % q for q in [rng.randint(0, 9)] + [0] * 8))
    if rng.random() < 0.15:
        L.insert(len(L) - 3, 'Zones    :%s' % zone_string(rng))
    c = {'kind': 'model', 'go': go, 'voa': '\r\n'.join(L), 'meth': rng.choice(['calc', 'calc', 'map'])}
    if rng.random() < 0.5:
        n = rng.choice([11, 11, 9])
        c['areafreq'] = ' '.join('%.2f' % rng.uniform(2, 30) for _ in range(n)) + (' 0.0' * (11 - n)) + '\n'
        if rng.random() < 0.1:
            c['areafreq'] = '5.0 7.0\n'                 # too short: end of file
    return c


def compare(c, r, g):
    if 'error' in g:
        return 'js-error', g['error'][-300:]
    if c['kind'] == 'abatch':
        if r['vgs'] != g['vgs']:
            ks = sorted(set(r['vgs']) | set(g['vgs']))
            bad = [k for k in ks if r['vgs'].get(k) != g['vgs'].get(k)]
            return 'differs-vg', '%s: ref %s js %s' % (bad, sorted(r['vgs']), sorted(g['vgs']))
    elif c['kind'] in ('area', 'model'):
        if r['decks'] != g['decks']:
            return 'differs-deck', diffline('\n'.join(r['decks']), '\n'.join(g['decks']), 0)
        for v in (r['vg'], g['vg']):                   # .vgN never opened (the run aborted first)
            while v and v[-1] is None:
                v.pop()
        for k, (a, b) in enumerate(zip(r['vg'], g['vg'])):
            if a != b:
                return 'differs-vg', diffline(a, b, k)
        if len(r['vg']) != len(g['vg']):
            return 'differs-vg', 'count'
    else:
        if r['out'] != g['out']:
            return 'differs-out', diffline(r['out'], g['out'], 0)
        if r['si'] != g['si']:
            return 'differs-si', diffline(r['si'], g['si'], 0)
    return ('identical-ub' if g.get('ub') else 'identical'), ''


def diffline(a, b, k):
    A, B = (a or '<none>').split('\n'), (b or '<none>').split('\n')
    for j in range(max(len(A), len(B))):
        x = A[j] if j < len(A) else '<EOF>'
        y = B[j] if j < len(B) else '<EOF>'
        if x != y:
            return 'file %d line %d of %d/%d:\n  ref %r\n  js  %r' % (k, j + 1, len(A), len(B), x[:120], y[:120])
    return ''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=30)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--kind', default='all')
    a = ap.parse_args()
    rng = random.Random(a.seed)
    fuzz.RICH = True
    kinds = ['si', 'zones', 'area', 'model', 'abatch'] if a.kind == 'all' else [a.kind]
    cases = [make_case(rng, kinds[i % len(kinds)], rng.random() < 0.75) for i in range(a.n)]
    database(False), database(True)                # create both before the threads start
    open(os.path.join(HERE, '_cirafjs.mjs'), 'w').write(JS)
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        refs = list(ex.map(oracle, cases))
        gots = list(ex.map(js, cases))
    stats, bad = {}, 0
    for i, (c, r, g) in enumerate(zip(cases, refs, gots)):
        k, msg = compare(c, r, g)
        key = '%s/%s %s' % (c['kind'], 'go' if c['go'] else 'stop', k)
        stats[key] = stats.get(key, 0) + 1
        if not k.startswith('identical'):
            bad += 1
            fp = os.path.join(ROOT, 'ref', 'fuzz_fail', 'ciraf_%d_%03d.json' % (a.seed, i))
            open(fp, 'w').write(json.dumps(c))
            print('case %d %s -> %s\n%s' % (i, key, fp, msg))
    print(json.dumps(stats, indent=1, sort_keys=True))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
