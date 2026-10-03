#!/usr/bin/env python3
"""Differential fuzz of AREA COVERAGE: random .voa area files through
`voacapl area calc` (Fortran oracle) and engine/voacap.js runArea.
Compares the generated decks (voaareax.daN), the grid files (.vgN) and,
with --state, the full COMMON state at every checkpoint of every grid point.

    python3 tools/fuzz_area.py -n 100 --seed 1 [--state] [--rand-ants] [--stop 3]
"""
import argparse
import concurrent.futures as cf
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fuzz  # noqa: E402
from oracle import run_area  # noqa: E402

ROOT = os.path.join(HERE, '..')
SAMPLES = ['samples/sample.%02d' % t for t in
           (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30,
            31, 32, 34, 35, 36, 37, 38, 39, 41, 43, 44, 45, 46, 47, 48)]
DEFAULTS = ['default/isotrope', 'default/const17.voa', 'default/swwhip.voa']


def latstr(rng, v, ns):
    form = rng.random()
    a = abs(v)
    if form < 0.6:
        return '%.2f%s' % (a, ns[0] if v >= 0 else ns[1])
    if form < 0.8:
        d = int(a)
        m = int(round((a - d) * 60)) % 60
        return '%d%s%02d' % (d, ns[0] if v >= 0 else ns[1], m)
    return '%.3f' % v


def make_voa(rng, ants):
    tlat = round(rng.uniform(-80, 80), 2)
    tlon = round(rng.uniform(-179.9, 179.9), 2)
    if rng.random() < 0.8:
        plat, plon = tlat, tlon
    else:
        plat, plon = round(rng.uniform(-70, 70), 2), round(rng.uniform(-179, 179), 2)
    gridtype = 0 if rng.random() < 0.7 else 1
    if gridtype == 0:
        ext = rng.choice([2000., 6000., 10000., 19000.])
        xmin, xmax = -ext * rng.uniform(.2, 1), ext * rng.uniform(.2, 1)
        ymin, ymax = -ext * rng.uniform(.2, 1), ext * rng.uniform(.2, 1)
    else:
        xmin = rng.choice([-180., -100., -20., 0., 100.])
        xmax = xmin + rng.choice([40., 80., 180., 360.])
        ymin = rng.choice([-90., -60., -20., 10.])
        ymax = min(90., ymin + rng.choice([30., 60., 120., 180.]))
    ngrid = rng.choice([2, 3, 3, 4, 5])
    nmon = rng.choice([1, 1, 2, 3])
    months = [float(rng.randint(1, 12)) for _ in range(nmon)]
    if rng.random() < 0.2:                         # daily coefficients (month.day)
        months = [m + rng.randint(1, 28) / 100. for m in months]
    ssns = [rng.choice([0, 10, 50, 100, 150, 200]) for _ in range(nmon)]
    hours = [rng.randint(1, 24) for _ in range(nmon)]
    freqs = [round(rng.uniform(2.0, 29.9), 3) for _ in range(nmon)]
    pad = lambda v, n: v + [0] * (n - len(v))
    method = rng.choice([30, 30, 30, 20, 21, 22, 16, 17, 18, 19, 23, 25])
    noise = rng.choice([1, 2, 3, 4, 5, 6, 145, 150, 164, 140])
    tx = rng.choice(ants)
    rx = rng.choice(ants + DEFAULTS * 3)
    path = 'Long ' if rng.random() < 0.1 else 'Short'
    beam = round(rng.uniform(0, 359.9), 1) if rng.random() < 0.7 else 0.0
    if rng.random() < 0.05:
        beam = -round(rng.uniform(2, 359), 1)          # non-terminated rhombic flag
    L = []
    L.append('Model    :VOACAP')
    L.append('Colors   :Black    :Blue     :Ignore   :%-9s:Red      :%s' %
             (rng.choice(['Ignore', 'BLACK', 'red']), rng.choice(['Black with shading', 'Bin color shading', 'Odd'])))
    L.append('Cities   :Receive.cty')
    np_ = rng.randint(1, 4)
    L.append('Nparms   :%5d' % np_)
    for i in range(np_):
        nl = rng.choice([0, 0, 2])
        L.append('Parameter:%-6s%4d' % (rng.choice(['MUF', 'DBU', 'SNRxx', 'REL']), nl) +
                 ''.join('%3d %7.2f' % (k + 1, 10.0 * k) for k in range(nl)))
    L.append('Transmit :%-10s%-10s%-20s %s' % (latstr(rng, tlat, 'NS'), latstr(rng, tlon, 'EW'), 'FUZZ TX', path))
    L.append('Pcenter  :%-10s%-10s%-20s' % (latstr(rng, plat, 'NS'), latstr(rng, plon, 'EW'), 'FUZZ CENTER'))
    L.append('Area     :%10.1f%10.1f%10.1f%10.1f' % (xmin, xmax, ymin, ymax))
    L.append('Gridsize :%5d%5d' % (ngrid, gridtype))
    L.append('Method   :%5d' % method)
    L.append('Coeffs   :%s' % rng.choice(['CCIR', 'CCIR', 'URSI']))
    L.append('Months   :' + ''.join('%7.2f' % m for m in pad(months, 9)))
    L.append('Ssns     :' + ''.join('%7d' % s for s in pad(ssns, 9)))
    L.append('Hours    :' + ''.join('%7d' % h for h in pad(hours, 9)))
    L.append('Freqs    :' + ''.join('%7.3f' % f for f in pad(freqs, 9)))
    L.append('System   :%5d%10.3f%5d%5d%10.3f%10.3f' % (noise, rng.choice([0.1, 1.0, 3.0, 0.5]),
                                                        rng.choice([50, 90, 95]), rng.choice([10, 48, 73, 24]),
                                                        rng.choice([3.0, 0.0, 10.0]), rng.choice([0.1, 0.85, 0.0])))
    L.append('Fprob    : 1.00 1.00 1.00 0.00')
    L.append('Rec Ants :[%-21s]  gain=%6.1f%6.1f' % (rx, rng.choice([0.0, 0.0, 3.0]), rng.choice([0.0, round(rng.uniform(0, 359), 1)])))
    L.append('Tx Ants  :[%-21s]%7.3f%6.1f %10.4f' % (tx, rng.choice([0.0, 0.0, round(rng.uniform(2, 30), 3)]),
                                                    beam, rng.choice([0.1, 1.0, 1.5, 100.0, 500.0, 0.005])))
    return '\r\n'.join(L) + '\r\n'


JS_TIMEOUT = 600


def opened(vg):
    """the .vgN texts, without the trailing files that were never opened"""
    t = [v[1] for v in vg]
    while t and t[-1] is None:
        t.pop()
    return t


class JSArea:
    def __init__(self):
        self.p = subprocess.Popen(['node', os.path.join(HERE, 'jsareabatch.mjs')], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)

    def run(self, voa, name, dump=False, antennas=None, inverse=False, mode=None):
        req = {'id': 0, 'voa': voa, 'name': name, 'dump': dump, 'inverse': inverse, 'mode': mode}
        if antennas:
            req['antennas'] = antennas
        self.p.stdin.write(json.dumps(req) + '\n')
        self.p.stdin.flush()
        import select
        r, _, _ = select.select([self.p.stdout], [], [], JS_TIMEOUT)
        if not r:                      # hung (e.g. a series that never converges on NaN)
            self.p.kill()
            self.__init__()
            return {'error': 'js-timeout after %ds' % JS_TIMEOUT}
        return json.loads(self.p.stdout.readline())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=50)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--jobs', type=int, default=os.cpu_count())
    ap.add_argument('--state', action='store_true')
    ap.add_argument('--rand-ants', action='store_true')
    ap.add_argument('--stop', type=int, default=0)
    ap.add_argument('--inverse', action='store_true', help='inverse area coverage (inv calc)')
    ap.add_argument('--mode', default=None, help='absorption mode W, I, A or a')
    ap.add_argument('--keep', default=os.path.join(ROOT, 'ref', 'fuzz_fail'))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    os.makedirs(a.keep, exist_ok=True)
    extra = {}
    ants = SAMPLES + DEFAULTS
    if a.rand_ants:
        os.makedirs(os.path.join(fuzz.ANT_DST, 'fz'), exist_ok=True)
        for k in range(max(30, a.n // 2)):
            name = 'fz/a%d_%04d' % (a.seed, k)
            txt = fuzz.random_antenna(rng, rng.choice(SAMPLES + list(fuzz.SYNTH)))
            open(os.path.join(fuzz.ANT_DST, name), 'w', encoding='latin-1').write(txt)
            extra[name] = txt
        ants = list(extra) + DEFAULTS
    voas = [make_voa(rng, ants) for _ in range(a.n)]
    names = ['fz%d_%04d.voa' % (a.seed, i) for i in range(a.n)]
    tmp = tempfile.mkdtemp(prefix='fuzzarea_')
    dumps = [os.path.join(tmp, 'ref%04d.dump' % i) if a.state else None for i in range(a.n)]
    variant = 'dbgv2' if a.state else 'r8v'

    def ref(i):
        try:
            return run_area(variant, voas[i], names[i], dumps[i], a.inverse, a.mode)
        except Exception as e:  # noqa: BLE001
            return e
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        refs = list(ex.map(ref, range(a.n)))
    js = JSArea()
    stats, bad = {}, 0
    for i in range(a.n):
        r = refs[i]
        g = js.run(voas[i], names[i], dump=a.state, antennas=extra or None, inverse=a.inverse, mode=a.mode)
        if isinstance(r, Exception):
            k = 'oracle-error' + (' js-error' if 'error' in g else ' js-ok')
        elif 'error' in g:
            k = 'js-error:' + g['error'].split('\n')[0][:90]
        elif r['decks'] != g['decks']:
            k = 'deck-diff'
        elif opened(r['vg']) != opened(g['vg']):
            k = 'vg-diff'
        else:
            k = 'identical'
            if a.state:
                jp = dumps[i] + '.js'
                open(jp, 'w').write(g['dump'])
                if not os.path.exists(dumps[i]):
                    open(dumps[i], 'w').close()
                p = subprocess.run([sys.executable, os.path.join(HERE, 'statediff.py'), dumps[i], jp, '--max', '5'],
                                   capture_output=True, text=True)
                if p.returncode != 0:
                    k = 'state-diff'
                    print(p.stdout[:1500])
                os.remove(jp)
        if k != 'identical' and g.get('ub'):
            print('UB case %d (%s): %s' % (i, k, '; '.join(g['ub'])))
            k = 'ub-differs'                      # Fortran read uninitialised memory
        stats[k] = stats.get(k, 0) + 1
        if k not in ('identical', 'ub-differs'):
            bad += 1
            kp = os.path.join(a.keep, 'area_%d_%04d.voa' % (a.seed, i))
            open(kp, 'w').write(voas[i])
            print('%s case %d -> %s' % (k, i, kp))
            if k == 'oracle-error':
                print('   ', str(r)[:300])
            if a.stop and bad >= a.stop:
                break
    print(json.dumps(stats, indent=1, sort_keys=True))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
