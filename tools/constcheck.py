#!/usr/bin/env python3
"""Check that every numeric literal in the ported Fortran appears, with the
same value, somewhere in the corresponding JS module.

Hand-transcribing constants that are split across fixed-form continuation
lines is error-prone (column 6 is the continuation marker, not a digit):
    ... * Y - 2.2
   13203E-4) ...      is 2.23203E-4, not 2.213203E-4
This tool joins continuation lines exactly like the compiler, extracts the
literals, and reports any whose value is absent from the JS file(s).

    python3 tools/constcheck.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from commons import logical_lines, SRC  # noqa: E402

ROOT = os.path.join(HERE, '..')
# Fortran file (relative to SRC) -> JS module(s) that port it
MAP = {
    'voacapw/blkdat.for': ['blkdat.js'],
    'voacapw/redmap.for': ['ionos.js'], 'voacapw/geom.for': ['ionos.js'],
    'voacapw/magvar.for': ['ionos.js'], 'voacapw/magfin.for': ['ionos.js'],
    'voacapw/noisy.for': ['ionos.js'], 'voacapw/sang.for': ['ionos.js'],
    'voacapw/geotim.for': ['ionos.js'], 'voacapw/cngtim.for': ['ionos.js'],
    'voacapw/virtim.for': ['ionos.js'], 'voacapw/timvar.for': ['ionos.js'],
    'voacapw/ef1var.for': ['ionos.js'], 'voacapw/versy.for': ['ionos.js'],
    'voacapw/f2var.for': ['ionos.js'], 'voacapw/esind.for': ['ionos.js'],
    'voacapw/ionset.for': ['ionos.js'], 'voacapw/setout.for': ['ionos.js'],
    'voacapw/curmuf.for': ['muf.js'], 'voacapw/lecden.for': ['muf.js'],
    'voacapw/gethp.for': ['muf.js'], 'voacapw/bendy.for': ['muf.js'],
    'voacapw/pen.for': ['muf.js'], 'voacapw/f2dis.for': ['muf.js'], 'voacapw/xlin.for': ['muf.js'],
    'voacapw/anois1.for': ['noise.js'], 'voacapw/genois.for': ['noise.js'],
    'voacapw/genfam.for': ['noise.js'], 'voacapw/gain.for': ['noise.js'],
    'voacapw/pwrdb.for': ['noise.js'], 'voacapw/prbmuf.for': ['noise.js'],
    'voacapw/fnorml.for': ['noise.js'], 'voacapw/syssy.for': ['noise.js'],
    'voacapw/selmod.for': ['modes.js'], 'voacapw/genion.for': ['modes.js'],
    'voacapw/fobby.for': ['modes.js'], 'voacapw/alosfv.for': ['modes.js', 'voacap.js'],
    'voacapw/setlng.for': ['modes.js'], 'voacapw/sigdis.for': ['modes.js'],
    'voacapw/findf.for': ['modes.js'], 'voacapw/penang.for': ['modes.js'],
    'voacapw/fdist.for': ['modes.js'], 'voacapw/inmuf.for': ['modes.js'],
    'voacapw/regmod.for': ['modes.js'], 'voacapw/esmod.for': ['modes.js'],
    'voacapw/esreg.for': ['modes.js'], 'voacapw/allmodes.for': ['modes.js'],
    'voacapw/gmloss.for': ['longpath.js'], 'voacapw/settxr.for': ['longpath.js'],
    'voacapw/seltxr.for': ['longpath.js'], 'voacapw/lngpat.for': ['longpath.js'],
    'voacapw/convh.for': ['longpath.js'], 'voacapw/gettop.for': ['longpath.js'],
    'voacapw/tabs.for': ['longpath.js'], 'voacapw/babs.for': ['longpath.js'],
    'voacapw/relbil.for': ['relbil.js'], 'voacapw/serprb.for': ['relbil.js'],
    'voacapw/mpath.for': ['relbil.js'],
    'voacapw/luffy.for': ['luffy.js'], 'voacapw/frqcom.for': ['luffy.js'],
    'voacapw/setluf.for': ['luffy.js'],
    'wp10dwin/antinit2.for': ['ccir.js'], 'wp10dwin/trigfun.for': ['ccir.js'],
    'wp10dwin/setmaxga.for': ['ccir.js'], 'wp10dwin/gainterp.for': ['ccir.js'],
    'wp10dwin/gainterb.for': ['ccir.js'], 'wp10dwin/parmprec.for': ['ccir.js'],
    'wp10dwin/refcof.for': ['ccir.js'], 'wp10dwin/surfim.for': ['ccir.js'],
    'wp10dwin/bessel.for': ['ccir.js'], 'wp10dwin/logparm.for': ['ccir.js'],
    'wp10dwin/curcal.for': ['ccir.js'], 'wp10dwin/parabol.for': ['ccir.js'],
    'wp10dwin/gainorm.for': ['ccir.js'], 'wp10dwin/azmax.for': ['ccir.js'],
    'wp10dwin/gainrel.for': ['ccir.js'], 'wp10dwin/ccirgain.for': ['ccir.js'],
    'wp10dwin/curtain.for': ['ccir.js'], 'wp10dwin/pattrn0.for': ['ccir.js'],
    'wp10dwin/dbltrap.for': ['ccir.js'], 'wp10dwin/f2.for': ['ccir.js'],
    'wp10dwin/antcal.for': ['ccir.js'], 'wp10dwin/dazel0.for': ['antenna.js'],
    'wp10dwin/ioninit.for': ['ioncap.js'], 'wp10dwin/iongain.for': ['ioncap.js'],
    'wp10dwin/cisi.for': ['ioncap.js'],
    'hfmufesw/mufesint.for': ['mufes.js'], 'hfmufesw/mufesgan.for': ['mufes.js'],
    'hfmufesw/csz1.for': ['mufes.js'], 'hfmufesw/onej.for': ['mufes.js'],
    'hfmufesw/sim.for': ['mufes.js'], 'hfmufesw/zmut.for': ['mufes.js'],
    'hfmufesw/coll.for': ['mufes.js'], 'hfmufesw/ech.for': ['mufes.js'],
    'hfmufesw/mutual.for': ['mufes.js'], 'hfmufesw/agauss.for': ['mufes.js'],
    'hfmufesw/react.for': ['mufes.js'], 'hfmufesw/resist.for': ['mufes.js'],
    'hfmufesw/cmpinv.for': ['mufes.js'], 'hfmufesw/matinv.for': ['mufes.js'],
    'hfmufesw/sqmult.for': ['mufes.js'], 'hfmufesw/cang.for': ['mufes.js'],
}

# real literals with a decimal point or exponent (integers are too common to check)
F_LIT = re.compile(r'(?<![\w.])(\d+\.\d*(?:[EeDd][+-]?\d+)?|\.\d+(?:[EeDd][+-]?\d+)?|\d+[EeDd][+-]?\d+)(?![\w.])')
J_LIT = re.compile(r'(?<![\w.])(\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+[eE][+-]?\d+|\d+)(?![\w.])')


def strip_strings(s):
    return re.sub(r"'[^']*'", "''", s)


def fortran_literals(path):
    out = set()
    for st in logical_lines(path):
        st = strip_strings(st)
        # spaces inside numbers are legal in fixed form ("2.  0") but rare; join "* *"
        for m in F_LIT.finditer(st.replace(' ', '') if False else st):
            v = float(m.group(1).replace('D', 'E').replace('d', 'e'))
            out.add((v, m.group(1)))
    return out


def js_values(files):
    vals = set()
    for f in files:
        txt = open(os.path.join(ROOT, 'engine', f)).read()
        for m in J_LIT.finditer(txt):
            vals.add(float(m.group(1)))
    return vals


def main():
    bad = 0
    for ffile, jfiles in sorted(MAP.items()):
        p = os.path.join(SRC, ffile)
        if not os.path.exists(p):
            continue
        js = js_values(jfiles)
        missing = sorted({lit for v, lit in fortran_literals(p) if v not in js and v != 0.0})
        if missing:
            bad += len(missing)
            print('%-28s missing in %s: %s' % (ffile, ','.join(jfiles), ' '.join(missing)))
    print('%d literal(s) not found' % bad)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
