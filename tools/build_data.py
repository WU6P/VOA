#!/usr/bin/env python3
"""Convert the VOACAP coefficient ASCII files to data/coeffs.json.

Reads exactly what coefbinw.f / fof2binw.f read (format 6E15.8, one READ
per array, each READ starting on a new record) and stores the values as
the doubles a float64 Fortran read produces (correctly rounded decimal).

Also packs the antenna files (antennas/**) as raw text, so the browser
needs no file system.

    python3 tools/build_data.py            # writes data/coeffs.json, data/antennas.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
SRC = os.path.join(ROOT, 'ref', 'voacapl', 'voacapl', 'itshfbc')

# order and shapes in coeffNN.asc (see coefbinw.f)
SECTIONS = [
    ('IKIM', (10, 6), 'I'), ('DUD', (5, 12, 5), 'E'), ('FAM', (14, 12), 'E'),
    ('SYS', (9, 16, 6), 'E'), ('FAKP', (29, 16, 6), 'E'), ('FAKABP', (2, 6), 'E'),
    ('XFM3CF', (9, 49, 2), 'E'), ('ANEW_BNEW_ACHI_BCHI', (10,), 'E'),
    ('FAKMAP', (29, 16), 'E'), ('ABMAP', (2, 3), 'E'), ('F2D', (16, 6, 6), 'E'),
    ('PERR', (9, 4, 6), 'E'), ('XESMCF', (7, 61, 2), 'E'), ('XPMAP', (29, 16, 2), 'E'),
    ('XESLCF', (5, 55, 2), 'E'), ('XESUCF', (5, 55, 2), 'E'), ('XERCOF', (9, 22, 2), 'E'),
]


def prod(t):
    n = 1
    for x in t:
        n *= x
    return n


def read_fixed(lines, i, n, width, per_line, conv):
    """One Fortran READ of n values with format (per_line Fwidth): returns (vals, next i)."""
    vals = []
    while len(vals) < n:
        rec = lines[i].rstrip('\r\n')
        i += 1
        for k in range(per_line):
            if len(vals) >= n:
                break
            fld = rec[k * width:(k + 1) * width]
            vals.append(conv(fld))
    return vals, i


def fnum(s):
    s = s.strip()
    return float(s) if s else 0.0


def inum(s):
    s = s.strip()
    return int(s) if s else 0


def coeff_month(path, month):
    lines = open(path, encoding='latin-1').read().split('\n')
    head = lines[0]
    assert int(head[6:8]) == month, (path, head)
    i = 1
    out = {}
    for name, shape, kind in SECTIONS:
        title = lines[i].strip()
        want = name.split('_')[0]
        assert title.startswith(want), (path, i, title, name)
        i += 1
        n = prod(shape)
        if kind == 'I':
            vals, i = read_fixed(lines, i, n, 5, 10, inum)
        else:
            vals, i = read_fixed(lines, i, n, 15, 6, fnum)
        out[name] = vals
    a = out.pop('ANEW_BNEW_ACHI_BCHI')
    out['ANEW'], out['BNEW'], out['ACHI'], out['BCHI'] = a[0:3], a[3:6], a[6:8], a[8:10]
    return out


def fof2(path):
    lines = open(path, encoding='latin-1').read().split('\n')
    i = 1  # title
    months = []
    for m in range(1, 13):
        assert int(lines[i].strip()[6:8]) == m or int(lines[i][6:8]) == m, (path, i, lines[i])
        i += 1
        vals, i = read_fixed(lines, i, 13 * 76 * 2, 15, 6, fnum)
        months.append(vals)
    return months


def daily(path):
    """fof2daly.asc: 9 sets of XF2COF(13,76,2), each a title line then
    list-directed values (fof2binw.f reads them with READ(21,*))."""
    lines = open(path, encoding='latin-1').read().replace('\r', '').split('\n')
    i = 1
    sets = []
    for k in range(9):
        i += 1                                     # 'Nth set of coefficients'
        vals = []
        while len(vals) < 13 * 76 * 2:
            vals += [float(x.replace('D', 'E').replace('d', 'e')) for x in lines[i].replace(',', ' ').split()]
            i += 1
        assert len(vals) == 13 * 76 * 2, (k, len(vals))
        sets.append(vals)
    return sets


def antennas():
    base = os.path.join(SRC, 'antennas')
    out = {}
    for root, _, files in os.walk(base):
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, base).replace(os.sep, '/')
            out[rel] = open(p, encoding='latin-1').read().replace('\r\n', '\n')
    return out


def main():
    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    coeff = {'months': [coeff_month(os.path.join(SRC, 'coeffs', 'coeff%02d.asc' % m), m) for m in range(1, 13)],
             'fof2': {'CCIR': fof2(os.path.join(SRC, 'coeffs', 'fof2CCIR.asc')),
                      'URSI': fof2(os.path.join(SRC, 'coeffs', 'fof2URSI.asc'))},
             'daily': daily(os.path.join(SRC, 'coeffs', 'fof2daly.asc')),
             # database/cirafp.911: the CIRAF test points (rdCIRAF reads them '(a4,i2,a1,i3,a1)')
             'ciraf': open(os.path.join(SRC, 'database', 'cirafp.911'), encoding='latin-1').read()
                      .replace('\r', '').split('\n')[:911],
             'source': 'voacapl c12a98b itshfbc/coeffs (ITS HFWIN32 16.1207)'}
    with open(os.path.join(ROOT, 'data', 'coeffs.json'), 'w') as fh:
        json.dump(coeff, fh, separators=(',', ':'))
    ants = antennas()
    with open(os.path.join(ROOT, 'data', 'antennas.json'), 'w') as fh:
        json.dump(ants, fh, separators=(',', ':'), sort_keys=True)
    print('coeffs.json: 12 months + fof2 CCIR/URSI; antennas.json: %d files' % len(ants))


if __name__ == '__main__':
    main()
