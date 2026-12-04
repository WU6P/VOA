#!/usr/bin/env python3
"""Copy hamcore's callsign data into the web page, and record what hamcore
itself answers so tests/hamloc.test.mjs can check web/hamloc.js (a port of
hamcore/locate.py) without hamcore installed.

    python3 tools/sync_hamcore.py [--hamcore ../hamcore]

Writes web/ham/cty.json, web/ham/dxcc.json, web/ham/itu.json (verbatim
copies, plus web/ham/SOURCE with the hamcore version and file hashes) and
tests/hamloc_golden.json: cty.locate_call (cty.dat first, the page's
answer) and locate.locate_call (the dxcc.json / ITU fallback) for ~2500 real
RBN callsigns plus the known-hard ones (call-area splits, portable prefixes,
ITU fallbacks, cty.dat exact calls), and maiden_to_latlon / parse_qth for a
spread of grids.
"""
import argparse
import glob
import hashlib
import io
import json
import os
import random
import shutil
import sys
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

HARD = ['WU6P', 'W1AW', 'K6XX', 'N0AX', 'KH6LC', 'AH6RE', 'NH7A', 'KH7K', 'KH7KK', 'KH2L', 'KH0A', 'AL7A', 'KL7RA',
        'KP4AA', 'KP3Z', 'KP2A', 'WP4X', 'EA8AH', 'EC8A', 'EA9IE', 'UA0SE', 'RA9AA', 'R9AA', 'R0AA', 'R5AA', 'R1FJM',
        'R1ANF', 'UA2FL', 'RA2F', 'UA3AA', 'TM2A', 'TM0R', 'F5ABC', 'VE3AA', 'VA3XX', 'VE7CC', 'VO1AA', 'VO2AA', 'VY1AA',
        'VY2TT', 'VY0A', 'VE8AA', 'JA1XYZ', 'JH4ABC', '4X4AA', '4Z5A', '3D2R', '3D2/R', 'FO/W6AA', 'W6AA/P', 'DL/WU6P',
        'WU6P/KH6', 'KH6/WU6P', 'VP8/G3XYZ', 'G4ABC', 'M0AAA', 'MM0AAA', 'GM3ABC', '2E0AAA', 'MW0A', 'GW4A', 'MI0A',
        'MD0A', 'MJ0A', 'MU0A', 'ZL1AA', 'VK2AA', 'ZS6AA', 'PY2AA', 'LU1AA', 'CE3A', 'BY1AA', 'BV2A', 'HL1A', 'DU1A',
        '9W2A', '9W6A', '9M2A', '9M6A', 'CT3A', 'CU2A', 'CQ8A', 'CR3A', 'OH0A', 'OJ0A', 'SV9A', 'SV5A', 'IS0A', 'IT9A',
        'KG4AA', 'KG4ABC', 'KG4A', 'A61A', 'HZ1A', '7Z1A', 'E51A', 'FK8A', 'FR4A', 'T88A', 'V73A', 'XX9A', 'ZZ9ZZ',
        'Q1AA', '1A0KM', 'RI1ANA', 'VP8A', 'CE0Y', 'HK0A', 'KC4AAA', 'K', '9', 'AB', 'W6/', '/P',
        # cty.dat: splits the ARRL table folds into a parent, exact calls, KG4 rule
        'NP4A', 'WP3R', 'NP2X', 'KV4FZ', 'T42A', 'HF9A', 'KG6ABC', 'KG9ABC', 'KG4AB', 'VK9XX', 'VK9NS',
        'IT9AAA', 'GM0AAA/P', 'EF6A', 'SX9A', 'CR2X', 'CR3A', '9M8A', 'DS5A', 'LU8DPM', 'VE2IM', 'KH7X',
        'AA7LE', 'E51JAN', '3G0YR', '3G1A', 'RI1FJ', 'R1FJM', 'JD1BQP', 'JA1XX/3', 'VP2EAA', 'VP2MAA']
GRIDS = ['CM87', 'CM87xi', 'cm87XI', 'JN58', 'JN58td', 'AA00', 'AA00aa', 'RR99', 'RR99xx', 'FN31pr', 'PM95vq',
         'QF56od', 'IO91wm', 'KP20le', 'GG66', 'BL11bh', 'AR09ax', 'JJ00aa']
QTH = ['37.3, -121.9', '-33.9 151.2', '0,0', '90,-180', '12.5 , 7', '1.5,2.5x', 'CM87', 'CM87xi', 'CM8', 'XX99', 'cm87']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--hamcore', default=os.path.join(ROOT, '..', 'hamcore'))
    a = ap.parse_args()
    sys.path.insert(0, os.path.abspath(a.hamcore))
    import hamcore
    from hamcore import cty, locate
    data = os.path.join(os.path.abspath(a.hamcore), 'hamcore', 'data')
    dst = os.path.join(ROOT, 'web', 'ham')
    os.makedirs(dst, exist_ok=True)
    src_lines = ['hamcore %s (%s)' % (hamcore.__version__, os.path.relpath(os.path.abspath(a.hamcore), ROOT))]
    for f in ('cty.json', 'dxcc.json', 'itu.json'):
        shutil.copyfile(os.path.join(data, f), os.path.join(dst, f))
        src_lines.append('%s sha256 %s' % (f, hashlib.sha256(open(os.path.join(dst, f), 'rb').read()).hexdigest()))
    open(os.path.join(dst, 'SOURCE'), 'w').write('\n'.join(src_lines) + '\n')

    calls = set()
    for z in sorted(glob.glob(os.path.join(ROOT, 'validate', 'rbn', '*.zip')))[:3]:
        with zipfile.ZipFile(z) as zf:
            for name in zf.namelist():
                for ln in io.TextIOWrapper(zf.open(name), encoding='latin-1'):
                    p = ln.split(',')
                    if len(p) > 6 and p[0] != 'callsign':
                        calls.add(p[0].split('-')[0])
                        calls.add(p[5])
    rng = random.Random(1)
    sample = sorted(rng.sample(sorted(calls), min(2500, len(calls)))) if calls else []
    out = {'hamcore': hamcore.__version__,
           'cty': cty.VERSION,
           'calls': [[c, cty.locate_call(c)] for c in HARD + sample],
           'calls_dxcc': [[c, locate.locate_call(c)] for c in HARD + sample],
           'grids': [[g, locate.maiden_to_latlon(g)] for g in GRIDS],
           'qth': [[q, locate.parse_qth(q)] for q in QTH]}
    json.dump(out, open(os.path.join(ROOT, 'tests', 'hamloc_golden.json'), 'w'), separators=(',', ':'))
    print('web/ham: %s, cty.dat %s; tests/hamloc_golden.json: %d calls (%d from RBN), '
          '%d via cty.dat, %d grids'
          % (src_lines[0], cty.VERSION, len(out['calls']), len(sample),
             sum(r['src'] == 'cty' for _, r in out['calls']), len(GRIDS)))


if __name__ == '__main__':
    main()
