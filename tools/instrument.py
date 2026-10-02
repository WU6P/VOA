#!/usr/bin/env python3
"""Insert DUMPCK checkpoint calls into a copy of the Fortran tree.
    python3 tools/instrument.py <tree>     (edits <tree>/voacapw in place)
Each hook is (file, regex of the statement AFTER which to insert, tag).
The JS engine emits the same tags at the same points."""
import re, sys, os
tree = sys.argv[1]
HOOKS = [
    ('hfmufs.for', r'^\s+call REDMAP\(SSN,MONTH\)', "REDMAP', MONTH, 0, 0"),
    ('hfmufs.for', r'^\s+call GEOM\s*$', "GEOM', MONTH, 0, 0"),
    ('hfmufs.for', r'^\s+CALL SANG\s*$', "SANG', MONTH, 0, 0"),
    ('hfmufs.for', r'^\s+CALL SETOUT\s*$', "SETOUT', MONTH, 0, 0"),
    ('hfmufs.for', r'^\s+CALL GEOTIM\(JT\)', "GEOTIM', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL VIRTIM\s*$', "VIRTIM', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL TIMVAR\s*$', "TIMVAR', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL F2VAR\s*$', "F2VAR', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+135 CALL ESIND\s*$', "ESIND', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+155 CALL IONSET\s*$', "IONSET', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL CURMUF\s*$', "CURMUF', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL LUFFY\(IPFG\)\s*$', "LUFFY', MONTH, JT, 0"),
    ('hfmufs.for', r'^\s+CALL SETLUF\s*$', "SETLUF', MONTH, JT, 0"),
    # area coverage: h = grid column IX, f = grid row IY
    ('hfarea.for', r'^\s+call REDMAP\(SSN,MONTH\)', "REDMAP', MONTH, 0, 0"),
    ('hfarea.for', r'^\s+CALL GEOM\b', "GEOM', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL SANG\b', "SANG', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL SETOUT\b', "SETOUT', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL GEOTIM\(JT\)', "GEOTIM', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL VIRTIM\b', "VIRTIM', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL TIMVAR\b', "TIMVAR', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL F2VAR\b', "F2VAR', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL ESIND\b', "ESIND', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL IONSET\b', "IONSET', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL CURMUF\b', "CURMUF', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL LUFFY\(IPFG\)', "LUFFY', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+CALL SETLUF\b', "SETLUF', MONTH, IX, IY"),
    ('hfarea.for', r'^\s+call outarea\(ix,iy\)', "OUTAREA', MONTH, IX, IY"),
]
for fn in sorted({h[0] for h in HOOKS}):
    p = os.path.join(tree, 'voacapw', fn)
    lines = open(p, encoding='latin-1').read().split('\n')
    out = []
    used = set()
    for line in lines:
        out.append(line)
        for i, (f, rx, tag) in enumerate(HOOKS):
            if f == fn and re.match(rx, line, re.I):
                used.add(i)
                out.append("      CALL DUMPCK('%s)" % tag)
    missing = [HOOKS[i][1] for i in range(len(HOOKS)) if HOOKS[i][0] == fn and i not in used]
    if missing:
        sys.exit('hooks not found in %s: %s' % (fn, missing))
    open(p, 'w', encoding='latin-1').write('\n'.join(out))
# add dumpst.for to the source list
mk = os.path.join(tree, 'voacapw', 'Makefile.am')
s = open(mk).read()
if 'dumpst.for' not in s:
    s = s.replace('voacapw.for\\', 'voacapw.for\\\n \tdumpst.for\\', 1)
    open(mk, 'w').write(s)
print('instrumented', tree)
