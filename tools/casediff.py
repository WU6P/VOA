#!/usr/bin/env python3
"""One deck through the r8v oracle and the JS port: report which outputs
differ (voacapx.out, fort.99, crash) and the first differing lines.
    python3 tools/casediff.py deck.dat [--n 3]"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import oracle  # noqa: E402
from fuzz import mask_f99  # noqa: E402
deck = sys.argv[1]
n = int(sys.argv[sys.argv.index('--n') + 1]) if '--n' in sys.argv else 3
r = oracle.run('r8v', open(deck).read(), None, True)
js = '''import("./engine/voacap.js").then(async m=>{const {loadData}=await import("./engine/data_node.js");
const fs=await import("fs");const r=m.runDeck(fs.readFileSync(process.argv[1],"utf8"),{data:loadData()});
process.stdout.write(JSON.stringify({out:r.out,fort99:r.fort99,crashed:r.crashed}))})'''
p = subprocess.run(['node', '-e', js, deck], capture_output=True, text=True, cwd=os.path.join(HERE, '..'))
if p.returncode:
    print('JS error:', p.stderr[-800:]); sys.exit(1)
g = json.loads(p.stdout)
print('crash: ref rc=%s  js=%s' % (r['rc'], g['crashed']))
for name, a, b in (('voacapx.out', r['out'] or '', g['out'] or ''), ('fort.99', mask_f99(r['fort99']), mask_f99(g['fort99']))):
    if a == b:
        print(name, 'identical'); continue
    A, B = a.split('\n'), b.split('\n')
    print(name, 'DIFFERS (lines %d vs %d)' % (len(A), len(B)))
    k = 0
    for i in range(max(len(A), len(B))):
        x = A[i] if i < len(A) else '<EOF>'
        y = B[i] if i < len(B) else '<EOF>'
        if x != y:
            print('  %5d ref %r' % (i + 1, x[:120])); print('        js  %r' % y[:120])
            k += 1
            if k >= n: break
