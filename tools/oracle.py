#!/usr/bin/env python3
"""Run a VOACAP oracle on an input deck in an isolated run directory.
    python3 tools/oracle.py r8 deck.dat [--dump dump.txt] > out.txt
variants: r4 (original float32), r8 (float64), dbg (float64 + state dump)."""
import os, shutil, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
REF = os.path.join(ROOT, 'ref')
HOMES = {'r4': 'home', 'r8': 'home_r8', 'dbg': 'home_r8', 'dbgv': 'home_r8', 'r8v': 'home_r8', 'dbgv2': 'home_r8', 'cov': 'home_r8'}


def run(variant, deck_text, dump=None, full=False, mode=None):
    """Returns voacapx.out text; with full=True a dict {out, fort99, rc}
    (out None if the program stopped before opening it)."""
    exe = os.path.join(REF, 'out_' + variant, 'voacapl')
    home = os.path.join(REF, HOMES[variant], 'itshfbc')
    d = tempfile.mkdtemp(prefix='voa_')
    try:
        open(os.path.join(d, 'voacapx.dat'), 'w').write(deck_text)
        env = dict(os.environ)
        env.pop('VOA_DUMP', None)
        if dump:
            env['VOA_DUMP'] = os.path.abspath(dump)
        # cwd = the run dir: unit 99 (INFORM debug output) opens fort.99 in the cwd
        opt = ['--absorption-mode=' + mode] if mode else []
        p = subprocess.run([exe, '-s'] + opt + ['--run-dir=' + d, home, 'voacapx.dat', 'voacapx.out'],
                           env=env, capture_output=True, text=True, timeout=600, cwd=d)
        outp = os.path.join(d, 'voacapx.out')
        out = open(outp, encoding='latin-1').read() if os.path.exists(outp) else None
        if full:
            rd = lambda n: open(os.path.join(d, n), encoding='latin-1').read() if os.path.exists(os.path.join(d, n)) else ''
            # fort.99 = INFORM debug unit; fort.16 = LU16 (AUXOUT / negative OUTGRAPH)
            return {'out': out, 'rc': p.returncode, 'fort99': rd('fort.99'), 'fort16': rd('fort.16')}
        if out is None:
            raise RuntimeError('oracle produced no output: %s %s' % (p.stdout, p.stderr))
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


def run_area(variant, voa_text, name='fz.voa', dump=None, inverse=False, mode=None):
    """`voacapl -s --run-dir=D HOME area calc NAME`; returns
    {'decks': [daN text], 'vg': [(name.vgN, text)]}."""
    exe = os.path.join(REF, 'out_' + variant, 'voacapl')
    home = os.path.join(REF, HOMES[variant], 'itshfbc')
    d = tempfile.mkdtemp(prefix='voaa_')
    try:
        open(os.path.join(d, name), 'w', encoding='latin-1').write(voa_text)
        env = dict(os.environ)
        env.pop('VOA_DUMP', None)
        if dump:
            env['VOA_DUMP'] = os.path.abspath(dump)
        opt = ['--absorption-mode=' + mode] if mode else []
        p = subprocess.run([exe, '-s'] + opt + ['--run-dir=' + d, home, 'inv' if inverse else 'area', 'calc', name],
                           env=env, capture_output=True, text=True, timeout=1800, cwd=d)
        decks, vg = [], []
        for k in range(1, 26):
            da = os.path.join(d, 'voaareax.da%d' % k)
            if not os.path.exists(da):
                break
            decks.append(open(da, encoding='latin-1').read())
            vname = name[:-2] + 'g%d' % k
            vp = os.path.join(d, vname)
            vg.append((vname, open(vp, encoding='latin-1').read() if os.path.exists(vp) else None))
        if not decks:
            raise RuntimeError('area oracle produced no decks: %s %s' % (p.stdout[-500:], p.stderr[-500:]))
        return {'decks': decks, 'vg': vg, 'rc': p.returncode, 'stderr': p.stderr[-2000:]}
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    dump = None
    if '--dump' in a:
        i = a.index('--dump'); dump = a[i + 1]; del a[i:i + 2]
    sys.stdout.write(run(a[0], open(a[1]).read(), dump))
