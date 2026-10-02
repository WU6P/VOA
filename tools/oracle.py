#!/usr/bin/env python3
"""Run a VOACAP oracle on an input deck in an isolated run directory.
    python3 tools/oracle.py r8 deck.dat [--dump dump.txt] > out.txt
variants: r4 (original float32), r8 (float64), dbg (float64 + state dump)."""
import os, shutil, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
REF = os.path.join(ROOT, 'ref')
HOMES = {'r4': 'home', 'r8': 'home_r8', 'dbg': 'home_r8', 'dbgv': 'home_r8', 'r8v': 'home_r8'}


def run(variant, deck_text, dump=None):
    exe = os.path.join(REF, 'out_' + variant, 'voacapl')
    home = os.path.join(REF, HOMES[variant], 'itshfbc')
    d = tempfile.mkdtemp(prefix='voa_')
    try:
        open(os.path.join(d, 'voacapx.dat'), 'w').write(deck_text)
        env = dict(os.environ)
        env.pop('VOA_DUMP', None)
        if dump:
            env['VOA_DUMP'] = os.path.abspath(dump)
        p = subprocess.run([exe, '-s', '--run-dir=' + d, home, 'voacapx.dat', 'voacapx.out'],
                           env=env, capture_output=True, text=True, timeout=600)
        outp = os.path.join(d, 'voacapx.out')
        if not os.path.exists(outp):
            raise RuntimeError('oracle produced no output: %s %s' % (p.stdout, p.stderr))
        return open(outp, encoding='latin-1').read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    dump = None
    if '--dump' in a:
        i = a.index('--dump'); dump = a[i + 1]; del a[i:i + 2]
    sys.stdout.write(run(a[0], open(a[1]).read(), dump))
