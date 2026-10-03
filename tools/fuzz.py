#!/usr/bin/env python3
"""Differential fuzzing: random VOACAP decks through the float64 Fortran
oracle and the JS port; compare voacapx.out byte-for-byte.

    python3 tools/fuzz.py -n 500 [--seed 1] [--jobs 8] [--methods 20,30]
                          [--keep DIR] [--r4]

On a mismatch the deck is saved under --keep (default ref/fuzz_fail/) and,
with --diagnose, both engines are re-run with state dumps and the first
diverging COMMON variable is printed (tools/statediff.py).
"""
import argparse
import concurrent.futures as cf
import json
import math
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXTRA_ANTS = {}
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
from oracle import run as oracle_run  # noqa: E402

ANTS_T = ['default/const17.voa', 'default/isotrope', 'default/swwhip.voa', 'samples/sample.00', 'samples/sample.11']
ANTS_R = ['default/swwhip.voa', 'default/isotrope', 'default/const17.voa', 'samples/sample.11']


def f(v, w, d):
    """Fortran-readable real field of width w that always contains a '.'
    (an F-field without one is read with an implied decimal point)."""
    s = ('%*.*f' % (w - 1, 0, v) + '.') if d == 0 else '%*.*f' % (w, d, v)
    if len(s) > w:
        raise ValueError((v, w, d))
    return s


def card(name, rest):
    return name.ljust(10)[:10] + rest


def rand_point(rng):
    r = rng.random()
    if r < 0.05:                                  # near a pole
        lat = rng.choice([1, -1]) * rng.uniform(80, 90)
    else:
        lat = math.degrees(math.asin(rng.uniform(-1, 1)))
    return lat, rng.uniform(-180, 180)


ANT_SRC = os.path.join(ROOT, 'ref', 'voacapl', 'voacapl', 'itshfbc', 'antennas')
ANT_DST = os.path.join(ROOT, 'ref', 'home_r8', 'itshfbc', 'antennas')
INT_PARAMS = {  # (type -> parameter indices that are counts/modes; never perturbed)
    1: {2, 6, 7, 10, 13}, 2: {2, 6, 7, 10}, 3: {2, 6, 7, 10}, 4: {2, 6, 7, 10}, 5: {2, 6}, 6: {2, 6},
    7: {2}, 8: {2}, 9: {2}, 10: {2, 9}, 11: {2}, 12: {2, 6, 7, 14, 15}, 26: {2, 6, 9}, 36: {2, 6, 9},
    34: {2, 12}, 43: {2, 12}, 47: {2, 9}, 21: {2}, 22: {2}, 23: {2}, 24: {2}, 25: {2}, 27: {2}, 28: {2},
    29: {2}, 30: {2}, 31: {2}, 32: {2}, 35: {2}, 37: {2}, 38: {2}, 39: {2}, 41: {2}, 44: {2}, 45: {2}, 46: {2},
}


SYNTH = {'synth/33': 33, 'synth/40': 40, 'synth/42': 42}   # HFMUFES types with no voacapl sample


def random_antenna(rng, sample):
    """Perturb the parameters of a sample antenna file; keep table lines.
    'synth/NN' re-types sample.31 as HFMUFES type NN (no sample exists)."""
    synth = SYNTH.get(sample)
    src = 'samples/sample.31' if synth else sample
    lines = open(os.path.join(ANT_SRC, src), encoding='latin-1').read().replace('\r', '').split('\n')
    if synth:
        tok = lines[3].split()[0]
        lines[3] = lines[3].replace(tok, str(synth), 1)
    n = int(lines[1].split()[0])
    jant = int(float(lines[3].split()[0]))
    fixed = INT_PARAMS.get(jant, {2})
    for i in range(1, n + 1):
        tok = lines[1 + i].split()[0]
        v = float(tok)
        if i in fixed:
            continue
        if i == 3:          # dielectric
            v = rng.choice([4.0, 10.0, 15.0, 80.0, 30.0])
        elif i == 4:        # conductivity
            v = rng.choice([.001, .01, .005, 5.0, .03])
        elif i == 5:        # operating freq (overwritten by ANTCALC)
            pass
        elif v != 0:
            v = v * rng.uniform(0.75, 1.25)
        elif rng.random() < 0.3:              # switch an off feature on (e.g. a ground screen)
            v = rng.choice([0.05, 0.3, 1.0, 5.0, 20.0, 60.0])
        rest = lines[1 + i][len(lines[1 + i]) - len(lines[1 + i].lstrip()) + len(tok):]
        lines[1 + i] = ' %10.5f%s' % (v, rest)
    if jant == 12:                            # NTIA curtain: -99999 asks PATTRN0 to integrate
        for k, ln in enumerate(lines):
            if ln.startswith('GainNorm =') and rng.random() < 0.3:
                vals = [ln[10 + 10 * j:20 + 10 * j] for j in range(5)]
                j = rng.randrange(5)
                vals[j] = '%10.3f' % -99999.0
                lines[k] = 'GainNorm =' + ''.join(vals)
    return '\n'.join(lines)


def make_deck(rng, methods, ants=None):
    tlat, tlon = rand_point(rng)
    r = rng.random()
    if r < 0.08:                                  # short hop
        rlat = max(-90, min(90, tlat + rng.uniform(-3, 3)))
        rlon = tlon + rng.uniform(-3, 3)
    elif r < 0.12:                                # near antipode
        rlat, rlon = -tlat + rng.uniform(-2, 2), tlon + 180 + rng.uniform(-2, 2)
    else:
        rlat, rlon = rand_point(rng)
    rlon = (rlon + 180) % 360 - 180
    rlat = max(-90, min(90, rlat))
    npsl = 1 if rng.random() < 0.1 else 0
    month = rng.randint(1, 12)
    ssn = rng.choice([0, 10, 50, 100, 150, 200, rng.randint(0, 200)])
    noise = rng.choice([-1, -2, -3, -4, 145, 150, 155, 164, rng.randint(120, 170)])
    amind = rng.choice([0.1, 0.5, 1.0, 3.0, round(rng.uniform(0.1, 9.9), 2)])
    lufp = rng.choice([50, 90, 95, rng.randint(10, 99)])
    rsn = rng.choice([10.0, 24.0, 38.0, 48.0, 73.0, round(rng.uniform(0, 99), 1)])
    pmp = rng.choice([3.0, 0.0, 10.0])
    dmp = rng.choice([0.1, 0.85, 0.0])
    fprob = [rng.choice([1.0, 1.0, 0.9, 1.1]), rng.choice([1.0, 1.0, 0.0]), rng.choice([1.0, 1.0, 0.95, 1.05]),
             rng.choice([0.0, 0.0, 0.7, 1.0])]
    nfreq = rng.choice([11, 11, 11, 9, 5, 1])
    freqs = sorted(round(rng.uniform(2, 30), 2) for _ in range(nfreq))
    freqs += [0.0] * (11 - nfreq)
    meth = rng.choice(methods)
    coeffs = rng.choice(['CCIR', 'CCIR', 'URSI'])
    ta = rng.choice(ants or ANTS_T)
    ra = rng.choice(ants or ANTS_R)
    tgain = rng.choice([0.0, 0.0, 6.0, 17.0, -3.0])
    if ants:                                   # design freq (0 = operating) / beam
        tgain = rng.choice([0.0, 0.0, round(rng.uniform(2, 30), 3), 0.85, 1.2])
    tbeam = rng.choice([0.0, 0.0, round(rng.uniform(0, 359.9), 1)]) if ants else 0.0
    rbeam = rng.choice([0.0, round(rng.uniform(0, 359.9), 1)]) if ants else 0.0
    pwr = rng.choice([0.1, 0.5, 1.0, 1.5, 100.0, 500.0])
    rg = rng.choice([0.0, 0.0, 3.0])
    path = 'L' if npsl else 'S'
    L = []
    L.append('LINEMAX      55       number of lines-per-page')
    L.append('COEFFS    ' + coeffs)
    L.append('TIME          1   24    1    1')
    L.append(card('MONTH', '%5d%s' % (rng.choice([1994, 2007, 2026, 2026, 2089] if CARDS else [1994, 2007, 2026]), f(month, 5, 2))))
    L.append(card('SUNSPOT', f(ssn, 5, 0)))
    L.append(card('LABEL', '%-20s%-20s' % ('FUZZ TX', 'FUZZ RX')))
    L.append(card('CIRCUIT', '%s%s%s%s%s%s%s%s  %s %5d' % (
        f(abs(tlat), 5, 2), 'N' if tlat >= 0 else 'S', f(abs(tlon), 9, 2), 'E' if tlon >= 0 else 'W',
        f(abs(rlat), 9, 2), 'N' if rlat >= 0 else 'S', f(abs(rlon), 9, 2), 'E' if rlon >= 0 else 'W', path, npsl)))
    L.append(card('SYSTEM', '%s%s%s%s%s%s%s' % (f(1.0, 5, 0), f(noise, 5, 0), f(amind, 5, 2), f(lufp, 5, 0),
                                               f(rsn, 5, 1), f(pmp, 5, 2), f(dmp, 5, 2))))
    L.append(card('FPROB', ''.join(f(x, 5, 2) for x in fprob)))
    L.append(card('ANTENNA', '%5d%5d%5d%5d%s[%-21s]%s%s' % (1, 1, 2, 30, f(tgain, 10, 3), ta, f(tbeam, 6, 1), f(pwr, 10, 4))))
    L.append(card('ANTENNA', '%5d%5d%5d%5d%s[%-21s]%s%s' % (2, 2, 2, 30, f(0.0, 10, 3), ra, f(rbeam, 6, 1), f(rg, 10, 4))))
    L.append(card('FREQUENCY', ''.join(f(x, 5, 2) for x in freqs)))
    L.append(card('METHOD', '%5d    0' % meth))
    if RICH:
        enrich(rng, L, methods)
    L.append('EXECUTE   %5d' % rng.choice([1, 2, 3]) if CARDS and rng.random() < 0.3 else 'EXECUTE')
    if RICH and rng.random() < 0.4:            # a second run in the same deck
        L.append(card('METHOD', '%5d    0' % rng.choice(methods)))
        if rng.random() < 0.5:
            nf2 = rng.choice([11, 3, 1])
            fr2 = sorted(round(rng.uniform(2, 30), 2) for _ in range(nf2)) + [0.0] * (11 - nf2)
            L.append(card('FREQUENCY', ''.join(f(x, 5, 2) for x in fr2)))
        L.append('EXECUTE')
    L.append('QUIT')
    return '\n'.join(L) + '\n'


RICH = False
CARDS = False
MODE = None
GRAPH_METHODS = [3, 4, 5, 6, 8, 9, 10, 11, 26, 27, 28, 29, 1, 7, 20, 30, 31]


def f5(v, d):
    return f(v, 5, d)


def extra_cards(rng, L):
    """Cards the basic generator never writes (all ported, otherwise untested):
    user ionosphere (SAMPLE/EFVAR/ESVAR/EDP + EXECUTE KRUN), INTEGRATE,
    TOPLINES/BOTLINES/INFORM, ANTOUT/FREEFORM, FPROB OFF, procedures,
    GROUP comments and the invalid/repeated-card error paths."""
    at = len(L) - 1                                   # before the METHOD card
    add = []
    ns = lambda v: 'N' if v >= 0 else 'S'
    if rng.random() < 0.3:
        add.append('INTEGRATE ' + (rng.choice(['OFF', '%5d' % rng.choice([0, 1, 2, 3])])))
    for i in range(1, 4):
        if rng.random() < 0.12:
            a, b, c = rng.uniform(-80, 80), rng.uniform(0, 99), rng.uniform(-80, 80)
            add.append('SAMPLE    %5d' % i + f5(abs(a), 2) + ns(a) + '    ' + f5(b, 2) + rng.choice('EW') + '    '
                       + f5(abs(c), 2) + ns(c) + '    ' + f5(rng.uniform(.03, .4), 2)
                       + ''.join(f5(v, 2) for v in (rng.uniform(.8, 1.7), rng.uniform(0, 23.9), rng.uniform(-1.4, 1.4),
                                                    rng.choice([0.0, 1.0]), rng.choice([.001, .01, 5.0]), rng.choice([4.0, 15.0, 80.0]))))
        if rng.random() < 0.15:
            add.append('EFVAR     %5d' % i + f5(rng.uniform(1.5, 4), 2) + f(20.0, 5, 1) + f(110.0, 5, 1)
                       + f5(rng.choice([0.0, rng.uniform(3, 6)]), 2) + f(rng.uniform(40, 80), 5, 1) + f(rng.uniform(170, 230), 5, 1)
                       + f5(rng.uniform(3, 14), 2) + f(rng.uniform(80, 140), 5, 1) + f(rng.uniform(230, 400), 5, 1))
        if rng.random() < 0.15:
            fs = sorted(rng.uniform(0, 8) for _ in range(3))
            add.append('ESVAR     %5d' % i + ''.join(f5(v, 2) for v in fs) + f(rng.uniform(95, 125), 5, 1))
    if rng.random() < 0.08:
        add.append('EDP       %5d' % rng.randint(1, 3) + 'ON        ')
        h = sorted(rng.uniform(70, 600) for _ in range(50))
        fn = sorted(rng.uniform(0, 150) for _ in range(50))
        for arr in (h, fn):
            for k in range(0, 50, 16):
                add.append(''.join(f(v, 5, 1) if v >= 99.9 else f5(v, 2) for v in arr[k:k + 16]))
    if rng.random() < 0.2:
        add.append('TOPLINES  ' + ''.join('%5d' % rng.choice([0, 1, 1]) for _ in range(14)))
    if rng.random() < 0.2:
        add.append('BOTLINES  ' + ''.join('%5d' % rng.choice([0, 1, 1]) for _ in range(14)))
    if rng.random() < 0.15:
        add.append('INFORM    %5d' % rng.randint(0, 255))
    if rng.random() < 0.1:
        add.append('ANTOUT    ' + rng.choice(['ON', 'OFF']))
    if rng.random() < 0.1:
        add.append('FREEFORM  ' + rng.choice(['ON', 'OFF']))
    if rng.random() < 0.1:
        add.append('FPROB     OFF')
    r = rng.random()
    if r < 0.15:                                      # FREQUENCY variants
        fr = {0: [-1.0] + [0.0] * 10,                 # FREL(1) < 0: 2-30 MHz sweep (RUNFREQS)
              1: [0.0] * 11,                          # all zero: FRQCOM complement each hour
              2: [0.0] + sorted(round(rng.uniform(2, 30), 2) for _ in range(5)) + [0.0] * 5}[int(r / 0.05)]
        for k, ln in enumerate(L):
            if ln.startswith('FREQUENCY'):
                L[k] = 'FREQUENCY ' + ''.join(f(x, 5, 2) for x in fr)
    if rng.random() < 0.1:
        add.append('COMMENT   GROUP %d' % rng.randint(1, 99))
    if rng.random() < 0.1:
        add = ['PROCEDURE MYPROC', 'SUNSPOT   ' + f5(rng.choice([10, 80, 160]), 0), 'END'] + add + ['MYPROC']
    if rng.random() < 0.05:
        add.append('EDP       %5d' % rng.randint(1, 3) + 'OFF')
    if rng.random() < 0.05:
        add.append(rng.choice(['AUXIN     OFF', 'AUXOUT    OFF', 'AUXOUT    ON', 'AUXOUT    ON', 'AUXIN     ON']))
    if rng.random() < 0.05:
        add.append('(BLANK)   ')
    if rng.random() < 0.04:                           # blank coordinates -> built-in default circuit
        for k, ln in enumerate(L):
            if ln.startswith('CIRCUIT'):
                L[k] = 'CIRCUIT   ' + ' ' * 36 + '  S     0'
    if rng.random() < 0.03:
        add.append('BOGUSCARD 1')                     # invalid card name
    if rng.random() < 0.03:
        add.append('SUNSPOT    50.')                  # repeated card
    L[at:at] = add


def enrich(rng, L, methods):
    """Vary the cards the basic generator keeps fixed: hours, months,
    page length, OUTGRAPH requests."""
    def setcard(name, text):
        for i, ln in enumerate(L):
            if ln.startswith(name):
                L[i] = text
                return
    if rng.random() < 0.6:
        h0 = rng.randint(0, 24)
        h1 = rng.randint(1, 24)
        step = rng.choice([1, 1, 2, 3, 5, 6, 0])
        itim = rng.choice([1, 1, -1, 0])
        setcard('TIME', 'TIME      %5d%5d%5d%5d' % (h0, h1, step, itim))
    if rng.random() < 0.5:
        nm = rng.randint(1, 4)
        months = rng.sample(range(1, 13), nm)
        if CARDS and rng.random() < 0.3:           # daily coefficients: month.day
            months = [m + rng.randint(1, 28) / 100. for m in months]
        year = rng.choice([1994, 2007, 2026, 2026, 2089] if CARDS else [1994, 2007, 2026])
        setcard('MONTH', 'MONTH     %5d' % year + ''.join(f(m, 5, 2) for m in months))
        setcard('SUNSPOT', 'SUNSPOT   ' + ''.join(f(rng.choice([0, 25, 80, 160]), 5, 0) for _ in months))
    if rng.random() < 0.4:
        setcard('LINEMAX', 'LINEMAX   %5d' % rng.choice([20, 30, 45, 66, 99]))
    if CARDS:
        extra_cards(rng, L)
    if rng.random() < 0.35:
        k = rng.randint(1, 5)
        req = [rng.choice(GRAPH_METHODS) * (-1 if CARDS and rng.random() < 0.3 else 1) for _ in range(k)] + [0] * (12 - k)
        L.insert(len(L) - 1, 'OUTGRAPH  ' + ''.join('%5d' % m for m in req))



JS_TIMEOUT = 600


class JS:
    def __init__(self):
        self.p = subprocess.Popen(['node', os.path.join(HERE, 'jsbatch.mjs')], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)

    def run(self, deck, dump=False, antennas=None):
        req = {'id': 0, 'deck': deck, 'dump': dump, 'mode': MODE}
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


F99_GARBAGE = re.compile(r'^( SKIP)(.{5})(.{11}.{7}.{8})(.{6})|^( MAX )(.{5})', re.M)


def mask_f99(t):
    """FINDF's SKIP/MAX debug lines print ICUSPSKP, SKPSPH and ICUSPMAX, which
    the Fortran never initialises unless set in the same call (stack garbage,
    e.g. 4096): masked in the comparison."""
    def sub(m):
        if m.group(1):
            return m.group(1) + '?????' + m.group(3) + '??????'
        return m.group(5) + '?????'
    return F99_GARBAGE.sub(sub, t or '')


def classify(a, b):
    if a == b:
        return 'identical'
    la, lb = a.split('\n'), b.split('\n')
    if len(la) != len(lb):
        return 'mismatch'
    nd = 0
    for x, y in zip(la, lb):
        if x != y:
            nd += 1
    return 'lines:%d' % nd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('-n', type=int, default=200)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--jobs', type=int, default=os.cpu_count())
    ap.add_argument('--methods', default='20,30')
    ap.add_argument('--keep', default=os.path.join(ROOT, 'ref', 'fuzz_fail'))
    ap.add_argument('--r4', action='store_true', help='also measure float32 oracle noise')
    ap.add_argument('--ants', default='', help='comma list of antenna files (relative to antennas/) to draw Tx/Rx from')
    ap.add_argument('--mode', default=None, help='absorption mode W, I, A or a (--absorption-mode)')
    ap.add_argument('--cards', action='store_true', help='with --rich: add the rarely used input cards')
    ap.add_argument('--rich', action='store_true', help='vary TIME/MONTH/LINEMAX, add OUTGRAPH and second runs')
    ap.add_argument('--rand-ants', default='', help='comma list of sample files to perturb into random antennas')
    ap.add_argument('--oracle', default='r8v', help='r8v (V8 math, exact) or r8 (platform libm)')
    ap.add_argument('--stop', type=int, default=0, help='stop after N failures')
    ap.add_argument('--state', action='store_true',
                    help='compare full COMMON-state dumps (dbg oracle) instead of printed output')
    a = ap.parse_args()
    methods = [int(x) for x in a.methods.split(',')]
    rng = random.Random(a.seed)
    global RICH, CARDS, MODE
    MODE = a.mode
    RICH = a.rich or a.cards
    CARDS = a.cards
    ants = [x for x in a.ants.split(',') if x]
    extra = {}
    if a.rand_ants:
        os.makedirs(os.path.join(ANT_DST, 'fz'), exist_ok=True)
        srcs = [x for x in a.rand_ants.split(',') if x]
        for k in range(max(40, a.n // 3)):
            name = 'fz/r%d_%04d' % (a.seed, k)
            txt = random_antenna(rng, rng.choice(srcs))
            open(os.path.join(ANT_DST, name), 'w', encoding='latin-1').write(txt)
            extra[name] = txt
        ants = list(extra)
    decks = [make_deck(rng, methods, ants) for _ in range(a.n)]
    global EXTRA_ANTS
    EXTRA_ANTS = extra
    os.makedirs(a.keep, exist_ok=True)
    if a.state:
        return state_mode(a, decks)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        refs = list(ex.map(lambda d: _safe(oracle_run, a.oracle, d, None, True, a.mode), decks))
        r4s = list(ex.map(lambda d: _safe(oracle_run, 'r4', d), decks)) if a.r4 else None
    js = JS()
    stats = {}
    fails = 0
    for i, deck in enumerate(decks):
        ref = refs[i]
        got = js.run(deck, antennas=EXTRA_ANTS)
        if isinstance(ref, Exception):
            k = 'oracle-error'
            res = k if 'error' in got else 'oracle-error/js-ok'
        elif 'error' in got:
            res = 'js-error:' + got['error'].split('\n')[0][:80]
        else:
            # voacapx.out, the INFORM debug file fort.99, and whether the run
            # died with a libgfortran runtime error (exit 2)
            rtext = '%s\n<<fort.99>>\n%s\n<<fort.16>>\n%s\n<<crash %s>>' % (ref['out'], mask_f99(ref['fort99']), ref['fort16'], ref['rc'] == 2)
            gtext = '%s\n<<fort.99>>\n%s\n<<fort.16>>\n%s\n<<crash %s>>' % (got['out'], mask_f99(got.get('fort99', '')), got.get('fort16', ''), bool(got.get('crashed')))
            res = classify(rtext, gtext)
        if res != 'identical' and got.get('ub'):
            res = 'ub-differs'                    # Fortran read uninitialised memory
            print('UB case %d: %s' % (i, '; '.join(got['ub'])))
        key = res if not res.startswith('lines:') else 'differs'
        stats[key] = stats.get(key, 0) + 1
        if res != 'identical' and not res.startswith('oracle-error') and res != 'ub-differs':
            fails += 1
            p = os.path.join(a.keep, 'case_%d_%05d.dat' % (a.seed, i))
            open(p, 'w').write(deck)
            print('FAIL #%d %s -> %s' % (i, res, p), flush=True)
            if a.stop and fails >= a.stop:
                break
        if r4s is not None and not isinstance(r4s[i], Exception) and not isinstance(ref, Exception):
            r = classify(ref, r4s[i])
            k = 'r4-vs-r8 ' + ('identical' if r == 'identical' else 'differs')
            stats[k] = stats.get(k, 0) + 1
    print(json.dumps(stats, indent=1, sort_keys=True))
    sys.exit(1 if fails else 0)


def state_mode(a, decks):
    import tempfile
    d = tempfile.mkdtemp(prefix='fuzzstate_')
    paths = [os.path.join(d, 'ref%05d.dump' % i) for i in range(len(decks))]
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(lambda i: _safe(oracle_run, 'dbgv', decks[i], paths[i], False, a.mode), range(len(decks))))
    js = JS()
    bad = 0
    worst = 0.0
    for i, deck in enumerate(decks):
        r = js.run(deck, dump=True, antennas=EXTRA_ANTS)
        if 'error' in r:
            print('JS error case', i, r['error'].split(chr(10))[0]); bad += 1; continue
        jp = paths[i] + '.js'
        open(jp, 'w').write(r['dump'])
        if not os.path.exists(paths[i]):          # run ended before any checkpoint
            open(paths[i], 'w').close()
        p = subprocess.run([sys.executable, os.path.join(HERE, 'statediff.py'), paths[i], jp, '--max', '5'],
                           capture_output=True, text=True)
        last = p.stdout.strip().split(chr(10))[-1]
        if p.returncode != 0 and r.get('ub'):
            print('UB case %d (state differs as expected): %s' % (i, '; '.join(r['ub'])))
            nub = globals().setdefault('NUB', [0]); nub[0] += 1
        elif p.returncode != 0:
            bad += 1
            kp = os.path.join(a.keep, 'state_%d_%05d.dat' % (a.seed, i))
            open(kp, 'w').write(deck)
            print('STATE DIFF case %d -> %s' % (i, kp)); print(p.stdout[:1500])
            if a.stop and bad >= a.stop:
                break
        else:
            try:
                worst = max(worst, float(last.split()[-1]))
            except ValueError:
                pass
        os.remove(jp)
    print('state-compared %d cases: %d with differences (+%d undefined-behaviour cases); worst in-tolerance rel diff %.3g'
          % (len(decks), bad, globals().get('NUB', [0])[0], worst))
    sys.exit(1 if bad else 0)


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception as e:  # noqa: BLE001
        return e


if __name__ == '__main__':
    main()
