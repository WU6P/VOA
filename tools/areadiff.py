#!/usr/bin/env python3
"""Run one .voa through the area oracle and the JS port; show differing lines.
    python3 tools/areadiff.py file.voa [variant]"""
import difflib, json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from oracle import run_area  # noqa: E402
f = sys.argv[1]
variant = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith('--') else 'r8v'
voa = open(f, encoding='latin-1').read()
name = os.path.basename(f)
inv = '--inverse' in sys.argv
r = run_area(variant, voa, name, None, inv)
p = subprocess.run(['node', os.path.join(HERE, 'jsarea.mjs'), f] + (['--inverse'] if inv else []), capture_output=True, text=True)
if p.returncode:
    print(p.stderr[-2000:]); sys.exit(1)
g = json.loads(p.stdout)
for k, (a, b) in enumerate(zip(r['decks'], g['decks'])):
    if a != b:
        print('--- deck %d' % (k + 1)); sys.stdout.writelines(list(difflib.unified_diff(a.splitlines(1), b.splitlines(1)))[:20])
for (n, a), (_, b) in zip(r['vg'], g['vg']):
    if a != b:
        print('--- %s' % n); sys.stdout.writelines(list(difflib.unified_diff((a or '').splitlines(1), b.splitlines(1), n=0))[:24])
