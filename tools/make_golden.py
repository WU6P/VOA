#!/usr/bin/env python3
"""Build tests/golden/golden.json.gz: inputs plus what the Fortran oracle
produced for them, so `npm test` proves parity without ref/.

Every case comes from the fuzz generators with fixed seeds:
  deck   point to point: each METHOD, every shipped antenna, perturbed and
         synthesised antennas, absorption modes, S/I, ZONES (stop and go).
         Expected voacapx.out, fort.99 (masked as in tools/fuzz.py), fort.16,
         the .si file, and for some a digest of the full state dump.
  area   area / inverse area / other AREAMAP models / Zones: decks and .vgN,
         some with a state digest.
  plot   distance and time plots: .out, .idx and the .dst bytes (sha256).
  batch  B and S batch: voacapb.out.
  abatch voaareaw.cir batch area: every .vgN left in the run directory.

The state digest replays the delta-encoded dump: at each checkpoint, the
variables whose value actually changed (NaN equals NaN, -0 equals 0) are
hashed as 'BLOCK NAME i <float64 bits hex>' in sorted order after the tag.
tests/golden_lib.mjs computes the same digest from the JS dump.

    python3 tools/make_golden.py            # needs ref/ (tools/make_oracles.sh)
"""
import concurrent.futures as cf
import gzip
import hashlib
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
import fuzz_area  # noqa: E402
import fuzz_batch  # noqa: E402
import fuzz_ciraf  # noqa: E402
import fuzz_plot  # noqa: E402
import oracle  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..'))
REF = os.path.join(ROOT, 'ref')
HOME = os.path.join(REF, 'home_r8', 'itshfbc')
OUT = os.path.join(ROOT, 'tests', 'golden', 'golden.json.gz')
SHIPPED = sorted(json.load(open(os.path.join(ROOT, 'data', 'antennas.json'))))
HARRIS = {'samples/sample.90', 'samples/sample.99'}      # external program, not ported


# ------------------------------------------------------------------ state digest
def canon(v):
    if v != v:
        return 'nan'
    if v == 0:
        return '0'
    return struct.pack('>d', v).hex()


def digest(path):
    state, h = {}, hashlib.sha256()
    for tag, delta in __import__('statediff').checkpoints(path):
        changed = []
        for key, val in delta.items():
            c = canon(val)
            if state.get(key, '0') != c:
                state[key] = c
                changed.append((key, c))
        h.update((tag + '\n').encode())
        for (b, n, i), c in sorted(changed):
            h.update(('%s %s %d %s\n' % (b, n, i, c)).encode())
    return h.hexdigest()


# ------------------------------------------------------------------ deck oracle
def run_deck(case, want_state):
    """voacapl in /tmp/gXXXX/run with a database sibling (rdCIRAF needs it);
    returns out, fort.99, fort.16, the .si file and the state digest."""
    t = tempfile.mkdtemp(prefix='g', dir='/tmp')
    run = os.path.join(t, 'run')
    os.mkdir(run)
    os.symlink(fuzz_ciraf.database(case.get('cirafGo', False)), os.path.join(t, 'database'))
    try:
        open(os.path.join(run, 'x.dat'), 'w').write(case['deck'])
        opt = ['--absorption-mode=' + case['mode']] if case.get('mode') else []
        res = {}
        for variant in (['r8v', 'dbgv'] if want_state else ['r8v']):
            env = dict(os.environ)
            env.pop('VOA_DUMP', None)
            dump = os.path.join(t, 'state.dump')
            if variant == 'dbgv':
                env['VOA_DUMP'] = dump
            for f in os.listdir(run):
                if f != 'x.dat':
                    os.remove(os.path.join(run, f))
            subprocess.run([os.path.join(REF, 'out_' + variant, 'voacapl'), '-s'] + opt + ['--run-dir=' + run, HOME,
                           'x.dat', 'x.out'], cwd=run, env=env, capture_output=True, timeout=1800,
                           stdin=subprocess.DEVNULL)
            rd = lambda f: (open(os.path.join(run, f), encoding='latin-1').read()
                            if os.path.exists(os.path.join(run, f)) else None)
            if variant == 'r8v':
                res = {'out': rd('x.out'), 'fort99': fuzz.mask_f99(rd('fort.99') or ''), 'fort16': rd('fort.16') or '',
                       'si': rd('x.si')}
            else:
                if not os.path.exists(dump):
                    open(dump, 'w').close()
                res['state'] = digest(dump)
        return res
    finally:
        shutil.rmtree(t, ignore_errors=True)


def run_area(case, want_state):
    if case.get('layout') or case.get('meth') or case.get('areafreq') is not None:
        r = fuzz_ciraf.oracle({'kind': 'model', 'go': case.get('cirafGo', False), 'voa': case['voa'],
                               'meth': case.get('meth') or 'calc', 'areafreq': case.get('areafreq')})
        res = {'decks': r['decks'], 'vg': r['vg']}
    else:
        r = oracle.run_area('r8v', case['voa'], name=case['name'], inverse=case.get('inverse', False),
                            mode=case.get('mode'))
        res = {'decks': r['decks'], 'vg': [v[1] for v in r['vg']]}
    while res['vg'] and res['vg'][-1] is None:
        res['vg'].pop()
    if want_state:
        d = tempfile.mkdtemp(prefix='gs')
        try:
            p = os.path.join(d, 'a.dump')
            oracle.run_area('dbgv2', case['voa'], name=case['name'], dump=p, inverse=case.get('inverse', False),
                            mode=case.get('mode'))
            if not os.path.exists(p):
                open(p, 'w').close()
            res['state'] = digest(p)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return res


def expect(case):
    k = case['kind']
    if k == 'deck':
        return run_deck(case, case.pop('_state', False))
    if k == 'area':
        return run_area(case, case.pop('_state', False))
    if k == 'plot':
        r = fuzz_plot.oracle(case['deck'], case['plot'])
        return {'out': r['out'], 'idx': r['idx'], 'dst': hashlib.sha256(r['dst'] or b'').hexdigest()}
    if k == 'batch':
        return {'out': fuzz_batch.oracle(case['input'])['out']}
    if k == 'abatch':
        r = fuzz_ciraf.oracle({'kind': 'abatch', 'go': case.get('cirafGo', False), 'files': case['files'],
                               'cir': case['cir']})
        return {'vgs': r['vgs']}
    raise ValueError(k)


# ------------------------------------------------------------------ corpus
def corpus():
    cases = []
    add = lambda c: cases.append(dict(c, id='%s-%03d' % (c['kind'], sum(x['kind'] == c['kind'] for x in cases))))
    fuzz.RICH = True
    fuzz.CARDS = True
    rng = random.Random(20261003)
    # every METHOD (state digest for each)
    for m in range(1, 31):
        add({'kind': 'deck', 'deck': fuzz.make_deck(rng, [m]), '_state': True})
    # every shipped antenna (two per deck), a spread of methods
    ants = [a for a in SHIPPED if a not in HARRIS]
    for k in range(0, len(ants), 2):
        pair = ants[k:k + 2]
        add({'kind': 'deck', 'deck': fuzz.make_deck(rng, [30, 20, 21, 22, 25, 23, 9, 28], pair), '_state': k % 8 == 0})
    # perturbed and synthesised antennas (embedded: they are not shipped)
    srcs = ['samples/sample.%s' % s for s in ('00', '06', '10', '11', '12', '13', '23', '25', '31', '34', '37',
                                              '44', '48')] + list(fuzz.SYNTH)
    os.makedirs(os.path.join(fuzz.ANT_DST, 'fz'), exist_ok=True)
    for k, src in enumerate(srcs):
        name = 'fz/golden_%02d' % k
        txt = fuzz.random_antenna(rng, src)
        open(os.path.join(fuzz.ANT_DST, name), 'w', encoding='latin-1').write(txt)
        add({'kind': 'deck', 'deck': fuzz.make_deck(rng, [30, 20, 22], [name, 'default/isotrope']),
             'antennas': {name: txt}, '_state': k % 3 == 0})
    # absorption modes
    for mode in 'WIAa':
        for _ in range(2):
            add({'kind': 'deck', 'deck': fuzz.make_deck(rng, [30, 20, 21, 22, 25]), 'mode': mode, '_state': True})
    # S/I and ZONES (stop and go)
    for kind in ('si', 'zones'):
        for go in (False, True, True, True):
            c = fuzz_ciraf.make_case(rng, kind, go)
            add({'kind': 'deck', 'deck': c['deck'], 'cirafGo': go})
    # area
    fuzz.CARDS = False
    for k in range(12):
        add({'kind': 'area', 'voa': fuzz_area.make_voa(rng, fuzz_area.DEFAULTS), 'name': 'fz.voa',
             'inverse': k % 4 == 3, 'mode': 'A' if k == 5 else None, '_state': k % 3 == 0})
    for kind in ('area', 'model', 'model', 'model', 'model'):
        go = rng.random() < 0.7
        c = fuzz_ciraf.make_case(rng, kind, go)
        add({'kind': 'area', 'voa': c['voa'], 'name': 'fz.voa', 'layout': 'ciraf', 'cirafGo': go,
             'meth': c.get('meth', 'calc'), 'areafreq': c.get('areafreq')})
    # plots, batch, area batch
    for k in range(6):
        add({'kind': 'plot', 'deck': fuzz.make_deck(rng, [30, 20, 21, 22, 25]), 'plot': ['distance', 'time'][k % 2]})
    brng = random.Random(7)
    for mode in 'BSBS':
        if mode == 'B':
            inp = {'mode': 'B', 'asc': fuzz_batch.make_asc(brng), 'cir': fuzz_batch.make_cir(brng, brng.randint(1, 3))}
        else:
            deck = fuzz.make_deck(brng, [30, 20, 21, 22, 25]).replace('EXECUTE\nQUIT\n', '')
            inp = {'mode': 'S', 'deck': deck + 'EXECUTE\nCIRCUIT   40.00N    10.00E    10.00S    50.00W  S     0\n'
                                          'EXECUTE\nQUIT\n'}
        add({'kind': 'batch', 'input': inp})
    for _ in range(3):
        c = fuzz_ciraf.make_case(rng, 'abatch', True)
        add({'kind': 'abatch', 'files': c['files'], 'cir': c['cir'], 'cirafGo': True})
    return cases


def main():
    cases = corpus()
    fuzz_ciraf.database(False), fuzz_ciraf.database(True)
    with cf.ThreadPoolExecutor(os.cpu_count()) as ex:
        exps = list(ex.map(expect, cases))
    for c, e in zip(cases, exps):
        c['expect'] = e
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    meta = {'source': 'voacapl c12a98b, r8 build linked to V8 fdlibm (ref/out_r8v, out_dbgv, out_dbgv2, out_plot)',
            'generator': 'tools/make_golden.py', 'cases': cases}
    with gzip.open(OUT, 'wt', encoding='utf-8') as fh:
        json.dump(meta, fh, separators=(',', ':'))
    kinds = {}
    for c in cases:
        kinds[c['kind']] = kinds.get(c['kind'], 0) + 1
    print('%d cases %s, %d with a state digest -> %s (%.1f MB)' % (
        len(cases), kinds, sum('state' in c['expect'] for c in cases), OUT, os.path.getsize(OUT) / 1e6))


if __name__ == '__main__':
    main()
