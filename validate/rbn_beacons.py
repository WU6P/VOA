#!/usr/bin/env python3
"""Does VOACAP predict what the Reverse Beacon Network actually hears?

Controlled experiment with the 18 NCDXF/IARU beacons (known site, 100 W into
a vertical, every band every 3 minutes) and the RBN's daily spot archives.

  extract  : rbn/YYYYMMDD.zip -> data/obs_<month>.json
             observation unit = (beacon, skimmer, band, UTC hour):
             days eligible  = beacon on the air that day on that band (some
                              skimmer spotted it) AND the skimmer was awake on
                              that band in that hour (>= AWAKE spots of anyone)
             days spotted   = of those, days the skimmer spotted the beacon
             Only skimmer/band pairs that spotted at least one NCDXF beacon on
             that band during the month are kept (proves the skimmer's
             passband covers the beacon frequency).
  predict  : node validate/predict.mjs (VOACAP method 30 for every circuit)
  score    : data/obs + data/pred -> REPORT.md (+ SVG figures)

    python3 validate/rbn_beacons.py extract --month 202609
    node validate/predict.mjs --month 202609 --ssn 87.6
    python3 validate/rbn_beacons.py score --month 202609
"""
import argparse
import csv
import io
import json
import math
import os
import re
import sys
import zipfile
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, 'rbn')
DATA = os.path.join(HERE, 'data')
AWAKE = 3                     # spots of anyone on the band in that hour

BANDS = {'20m': 14.100, '17m': 18.110, '15m': 21.150, '12m': 24.930, '10m': 28.200}
# NCDXF/IARU International Beacon Project sites (Maidenhead locators, ncdxf.org)
BEACONS = {
    '4U1UN': 'FN30AS', 'VE8AT': 'EQ79AX', 'W6WX': 'CM97BD', 'KH6RS': 'BL10TS',
    'ZL6B': 'RE78TW', 'VK6RBP': 'OF87AV', 'JA2IGY': 'PM84JK', 'RR9O': 'NO14KX',
    'VR2B': 'OL72BG', '4S7B': 'MJ96WV', 'ZS6DN': 'KG44DC', '5Z4B': 'KI88KS',
    '4X6TU': 'KM72JB', 'OH2B': 'KP20DH', 'CS3B': 'IM12OR', 'LU4AA': 'GF05TJ',
    'OA4B': 'FH17MW', 'YV5B': 'FJ69CC',
}


def locator(grid):
    """Maidenhead (4 or 6 char) -> (lat, lon) of the square centre."""
    g = grid.strip().upper()
    lon = (ord(g[0]) - 65) * 20 - 180
    lat = (ord(g[1]) - 65) * 10 - 90
    lon += int(g[2]) * 2
    lat += int(g[3])
    if len(g) >= 6 and g[4].isalpha():
        lon += (ord(g[4]) - 65) * (2 / 24) + 1 / 24
        lat += (ord(g[5]) - 65) * (1 / 24) + 1 / 48
    else:
        lon += 1
        lat += 0.5
    return round(lat, 4), round(lon, 4)


def skimmer_grids():
    """RBN skimmer list (reversebeacon.net status page) -> {call: grid}."""
    t = open(os.path.join(RAW, 'skimmers_status.html'), encoding='utf-8', errors='replace').read()
    out = {}
    for m in re.finditer(r'c=([A-Z0-9/\-]+)&t=de".*?<td>([A-R]{2}[0-9]{2}(?:[A-X]{2})?)</td>', t, re.S | re.I):
        out[m.group(1).upper()] = m.group(2).upper()
    return out


def gc_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def extract(month):
    days = sorted(f for f in os.listdir(RAW) if f.startswith(month) and f.endswith('.zip'))
    if not days:
        sys.exit('no archives for %s in %s' % (month, RAW))
    grids = skimmer_grids()
    elig = defaultdict(int)       # (bcn, skim, band, hour) -> days eligible
    seen = defaultdict(int)       # ... -> days spotted
    dbs = defaultdict(list)       # ... -> best SNR (dB) on each spotted day
    heard_month = set()           # (skim, band) that spotted any beacon this month
    for zf in days:
        awake = defaultdict(int)  # (skim, band, hour) -> spots of anyone
        best = {}                 # (bcn, skim, band, hour) -> best db that day
        on_air = set()            # (bcn, band)
        with zipfile.ZipFile(os.path.join(RAW, zf)) as z:
            name = z.namelist()[0]
            with z.open(name) as fh:
                rd = csv.reader(io.TextIOWrapper(fh, encoding='latin-1'))
                next(rd, None)
                for row in rd:
                    if len(row) < 13 or row[4] not in BANDS:
                        continue
                    skim = row[0].upper()
                    band = row[4]
                    hour = int(row[10][11:13])
                    awake[(skim, band, hour)] += 1
                    dx = row[5].upper()
                    if dx in BEACONS and row[12] == 'CW':
                        try:
                            db = int(row[9])
                        except ValueError:
                            continue
                        k = (dx, skim, band, hour)
                        best[k] = max(best.get(k, -99), db)
                        on_air.add((dx, band))
                        heard_month.add((skim, band))
        for (skim, band, hour), n in awake.items():
            if n < AWAKE:
                continue
            for bcn in BEACONS:
                if (bcn, band) not in on_air:
                    continue
                k = (bcn, skim, band, hour)
                elig[k] += 1
                if k in best:
                    seen[k] += 1
                    dbs[k].append(best[k])
        print('  %s: %d spots-of-beacon keys, %d on-air beacon/bands' % (zf, len(best), len(on_air)), flush=True)
    obs = []
    nogrid = set()
    for k, n in elig.items():
        bcn, skim, band, hour = k
        if (skim, band) not in heard_month:
            continue
        g = grids.get(skim) or grids.get(skim.split('-')[0])
        if not g:
            nogrid.add(skim)
            continue
        obs.append({'b': bcn, 's': skim, 'band': band, 'h': hour, 'n': n, 'k': seen.get(k, 0),
                    'db': sorted(dbs.get(k, []))})
    skims = {o['s'] for o in obs}
    sk = {s: (grids.get(s) or grids.get(s.split('-')[0])) for s in skims}
    os.makedirs(DATA, exist_ok=True)
    out = {'month': month, 'days': len(days), 'awake_threshold': AWAKE,
           'beacons': {b: {'grid': g, 'latlon': locator(g)} for b, g in BEACONS.items()},
           'skimmers': {s: {'grid': g, 'latlon': locator(g)} for s, g in sk.items()},
           'bands': BANDS, 'obs': obs, 'skimmers_without_grid': sorted(nogrid)}
    json.dump(out, open(os.path.join(DATA, 'obs_%s.json' % month), 'w'))
    print('%d observation units (%d skimmers, %d without a grid square dropped)' % (len(obs), len(skims), len(nogrid)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['extract', 'score'])
    ap.add_argument('--month', required=True)
    ap.add_argument('--pred', default=None, help='prediction file tag (default: all pred_<month>_*.json)')
    a = ap.parse_args()
    if a.cmd == 'extract':
        extract(a.month)
    else:
        import score
        score.run(a.month, a.pred)


if __name__ == '__main__':
    main()
