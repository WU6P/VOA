#!/usr/bin/env python3
"""Locate the first divergence between the Fortran (dbg) and JS for a deck.
    python3 tools/diagnose.py deck.dat [statediff args...]"""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from oracle import run
from fuzz import JS
deck = open(sys.argv[1]).read()
d = tempfile.mkdtemp(prefix='diag_')
ref_dump, js_dump = os.path.join(d, 'ref.dump'), os.path.join(d, 'js.dump')
ref_out = run(os.environ.get('VOA_ORACLE', 'dbgv'), deck, ref_dump)
r = JS().run(deck, dump=True)
if 'error' in r:
    print('JS error:', r['error']); sys.exit(2)
open(js_dump, 'w').write(r['dump'])
open(os.path.join(d, 'ref.out'), 'w').write(ref_out)
open(os.path.join(d, 'js.out'), 'w').write(r['out'])
print('outputs + dumps in', d)
sys.exit(subprocess.call([sys.executable, os.path.join(HERE, 'statediff.py'), ref_dump, js_dump] + sys.argv[2:]))
