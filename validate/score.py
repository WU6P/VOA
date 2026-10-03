"""Score VOACAP against RBN beacon observations (see rbn_beacons.py).

Every observation unit (beacon, skimmer, band, UTC hour) carries n eligible
days and k days the beacon was spotted.  A model gives p = P(spotted on a
given day).  Models:

  voacap      p = P(SNR >= T) from VOACAP's median SNR and decile deviations
              (the same normal model VOACAP's REL uses); one detection
              threshold T in dB-Hz is fitted on the training skimmers.
  climatology p = base rate per band and hour (training skimmers).
  distance    p = rate per band, hour and 1000-km distance bin (training).
  voacap+dist logistic blend of the two (training) - does VOACAP add
              information a distance table does not have?

Skimmers are split in two by a hash of the call: everything is fitted on one
half and scored on the other (held-out receivers).
"""
import glob
import hashlib
import json
import math
import os
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')


def phi(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def p_voacap(row, T):
    """P(SNR >= T): normal with the lower/upper decile deviations (/1.28)."""
    _, snr, lw, up = row
    if snr >= T:
        s = max(lw, 0.1) / 1.2816
    else:
        s = max(up, 0.1) / 1.2816
    return min(max(phi((snr - T) / s), 1e-4), 1 - 1e-4)


def split(call):
    return int(hashlib.md5(call.encode()).hexdigest(), 16) % 2


def gc_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(min(1, math.sqrt(h)))


def logloss(units, pf):
    s = w = 0.0
    for u in units:
        p = min(max(pf(u), 1e-4), 1 - 1e-4)
        s -= u['k'] * math.log(p) + (u['n'] - u['k']) * math.log(1 - p)
        w += u['n']
    return s / w


def brier(units, pf):
    s = w = 0.0
    for u in units:
        p = pf(u)
        s += u['k'] * (1 - p) ** 2 + (u['n'] - u['k']) * p ** 2
        w += u['n']
    return s / w


def auc(units, pf):
    """Probability a random spotted day ranks above a random unspotted one."""
    pts = sorted(((pf(u), u['k'], u['n'] - u['k']) for u in units), key=lambda x: x[0])
    tot_pos = sum(x[1] for x in pts)
    tot_neg = sum(x[2] for x in pts)
    if not tot_pos or not tot_neg:
        return float('nan')
    neg_below = 0.0
    s = 0.0
    i = 0
    while i < len(pts):
        j = i
        pos = neg = 0
        while j < len(pts) and pts[j][0] == pts[i][0]:
            pos += pts[j][1]
            neg += pts[j][2]
            j += 1
        s += pos * (neg_below + 0.5 * neg)
        neg_below += neg
        i = j
    return s / (tot_pos * tot_neg)


def rate_table(units, keyf, prior=0.5, strength=2.0):
    k = defaultdict(float)
    n = defaultdict(float)
    for u in units:
        kk = keyf(u)
        k[kk] += u['k']
        n[kk] += u['n']
    glob_rate = sum(k.values()) / max(sum(n.values()), 1)
    return lambda u: (k[keyf(u)] + strength * glob_rate) / (n[keyf(u)] + strength)


def fit_logistic(units, feats, iters=300, lr=0.5):
    """Weighted logistic regression by gradient descent (tiny, dependency-free)."""
    d = len(feats(units[0]))
    w = [0.0] * (d + 1)
    N = sum(u['n'] for u in units)
    X = [feats(u) for u in units]
    for _ in range(iters):
        g = [0.0] * (d + 1)
        for u, x in zip(units, X):
            z = w[0] + sum(wi * xi for wi, xi in zip(w[1:], x))
            p = 1 / (1 + math.exp(-max(min(z, 30), -30)))
            err = u['n'] * p - u['k']
            g[0] += err
            for i, xi in enumerate(x):
                g[i + 1] += err * xi
        w = [wi - lr * gi / N for wi, gi in zip(w, g)]
    return lambda u: 1 / (1 + math.exp(-max(min(w[0] + sum(wi * xi for wi, xi in zip(w[1:], feats(u))), 30), -30)))


def logit(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def svg_reliability(series, path, title):
    W, H, M = 420, 360, 48
    x = lambda v: M + v * (W - 2 * M)
    y = lambda v: H - M - v * (H - 2 * M)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" font-family="sans-serif" font-size="11">' % (W, H),
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="%d" y="20" font-size="13" font-weight="bold">%s</text>' % (M, title),
           '<line x1="%f" y1="%f" x2="%f" y2="%f" stroke="#bbb" stroke-dasharray="4 3"/>' % (x(0), y(0), x(1), y(1))]
    for t in (0, .25, .5, .75, 1):
        out.append('<text x="%f" y="%f" text-anchor="middle" fill="#555">%g</text>' % (x(t), H - M + 16, t))
        out.append('<text x="%f" y="%f" text-anchor="end" fill="#555">%g</text>' % (M - 6, y(t) + 4, t))
    out.append('<text x="%f" y="%f" text-anchor="middle">predicted probability</text>' % (W / 2, H - 10))
    out.append('<text transform="translate(14,%f) rotate(-90)" text-anchor="middle">observed fraction of days</text>' % (H / 2))
    out.append('<rect x="%f" y="%f" width="%f" height="%f" fill="none" stroke="#333"/>' % (x(0), y(1), x(1) - x(0), y(0) - y(1)))
    colors = ['#1f6f8b', '#c0612b', '#5a8f3d', '#7b5ea7']
    for (name, pts), c in zip(series, colors):
        d = ' '.join('%s%.1f,%.1f' % ('M' if i == 0 else 'L', x(p), y(o)) for i, (p, o, _) in enumerate(pts))
        out.append('<path d="%s" fill="none" stroke="%s" stroke-width="2"/>' % (d, c))
        for p, o, n in pts:
            out.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (x(p), y(o), 2 + min(6, math.log10(1 + n)), c))
    for i, ((name, _), c) in enumerate(zip(series, colors)):
        out.append('<rect x="%f" y="%f" width="12" height="3" fill="%s"/><text x="%f" y="%f">%s</text>'
                   % (x(0) + 10, y(1) + 14 + 16 * i, c, x(0) + 28, y(1) + 18 + 16 * i, name))
    out.append('</svg>')
    open(path, 'w').write('\n'.join(out))


def reliability_points(units, pf, nb=10):
    k = [0.0] * nb
    n = [0.0] * nb
    ps = [0.0] * nb
    for u in units:
        p = pf(u)
        b = min(int(p * nb), nb - 1)
        k[b] += u['k']
        n[b] += u['n']
        ps[b] += p * u['n']
    return [(ps[i] / n[i], k[i] / n[i], n[i]) for i in range(nb) if n[i] > 0]


def run(month, tag=None):
    obs = json.load(open(os.path.join(DATA, 'obs_%s.json' % month)))
    preds = sorted(glob.glob(os.path.join(DATA, 'pred_%s_%s.json' % (month, tag or '*'))))
    lines = ['# VOACAP vs the Reverse Beacon Network: %s' % month, '']
    units_all = obs['obs']
    B = obs['beacons']
    S = obs['skimmers']
    for u in units_all:
        u['km'] = gc_km(B[u['b']]['latlon'], S[u['s']]['latlon'])
    tot_n = sum(u['n'] for u in units_all)
    tot_k = sum(u['k'] for u in units_all)
    lines += ['Ground truth: %d RBN daily archives, %d NCDXF beacons, %d skimmers, %d observation units '
              '(beacon x skimmer x band x UTC hour), %d eligible beacon-days of which %d spotted (%.1f%%).'
              % (obs['days'], len({u['b'] for u in units_all}), len(S), len(units_all), tot_n, tot_k, 100. * tot_k / tot_n), '']
    for pf_path in preds:
        P = json.load(open(pf_path))
        pred = P['pred']
        units = []
        for u in units_all:
            r = pred.get(u['b'] + '|' + u['s'])
            if not r or 'error' in r:
                continue
            row = r[u['band']][u['h']]
            if row is None:
                continue
            u = dict(u, row=row)
            units.append(u)
        train = [u for u in units if split(u['s']) == 0]
        test = [u for u in units if split(u['s']) == 1]
        # fit the detection threshold T (dB-Hz) on the training skimmers
        best = None
        for T in [x * 0.5 for x in range(-20, 141)]:
            ll = logloss(train, lambda u: p_voacap(u['row'], T))
            if best is None or ll < best[0]:
                best = (ll, T)
        T = best[1]
        pv = lambda u: p_voacap(u['row'], T)
        clim = rate_table(train, lambda u: (u['band'], u['h']))
        dist = rate_table(train, lambda u: (u['band'], u['h'], int(u['km'] // 1000)))
        blend = fit_logistic(train, lambda u: [logit(pv(u)), logit(dist(u))])
        mods = [('VOACAP', pv), ('climatology (band x hour)', clim), ('distance table (band x hour x 1000 km)', dist),
                ('VOACAP + distance (logistic blend)', blend)]
        lines += ['## SSN %s, man-made noise %s dBW (%s)' % (P['ssn'], P['noise'], os.path.basename(pf_path)), '',
                  'Detection threshold fitted on training skimmers: **T = %.1f dB-Hz** (median SNR in 1 Hz '
                  'that a CW skimmer needs; for a ~50 Hz matched filter that is %.1f dB SNR).' % (T, T - 17.0), '',
                  'Scores on the **held-out** skimmers (%d units, %d skimmer-days):' % (len(test), sum(u['n'] for u in test)), '',
                  '| model | AUC (ranking) | Brier | log-loss |', '|---|---:|---:|---:|']
        base_ll = logloss(test, clim)
        for name, f in mods:
            lines.append('| %s | %.3f | %.4f | %.4f |' % (name, auc(test, f), brier(test, f), logloss(test, f)))
        lines += ['', 'Per band (held-out, AUC):', '', '| band | units | spotted | VOACAP | climatology | distance |',
                  '|---|---:|---:|---:|---:|---:|']
        for band in obs['bands']:
            tb = [u for u in test if u['band'] == band]
            if not tb:
                continue
            kk = sum(u['k'] for u in tb)
            nn = sum(u['n'] for u in tb)
            lines.append('| %s | %d | %.1f%% | %.3f | %.3f | %.3f |' % (band, len(tb), 100. * kk / nn, auc(tb, pv), auc(tb, clim), auc(tb, dist)))
        # 1. clock alignment: VOACAP hour JT vs the RBN hour h..h+59 min
        lines += ['', 'Clock alignment (held-out AUC with VOACAP\'s hour shifted): ' + ', '.join(
            '%+d h: %.3f' % (sh, auc(test, lambda u, sh=sh: p_voacap(pred[u['b'] + '|' + u['s']][u['band']][(u['h'] + sh) % 24], T)))
            for sh in (-1, 0, 1)) + '.']
        # 2. "when" vs "where": ranking hours within one circuit and band
        def within(f):
            g = defaultdict(list)
            for u in test:
                g[(u['b'], u['s'], u['band'])].append(u)
            num = den = 0.0
            for us in g.values():
                pos = sum(u['k'] for u in us)
                neg = sum(u['n'] - u['k'] for u in us)
                if pos and neg:
                    a = auc(us, f)
                    num += a * pos * neg
                    den += pos * neg
            return num / den if den else float('nan')
        lines += ['', 'Ranking the hours of the day **within** one circuit and band ("when is it open?"): '
                  'VOACAP %.3f, climatology %.3f, distance table %.3f (AUC, held-out).'
                  % (within(pv), within(clim), within(dist))]
        # 3. an honest baseline: the empirical table learned from the PREVIOUS month
        prev = '%04d%02d' % ((int(month[:4]), int(month[4:]) - 1) if int(month[4:]) > 1 else (int(month[:4]) - 1, 12))
        pp = os.path.join(DATA, 'obs_%s.json' % prev)
        if os.path.exists(pp):
            po = json.load(open(pp))
            pu = po['obs']
            for u in pu:
                u['km'] = gc_km(po['beacons'][u['b']]['latlon'], po['skimmers'][u['s']]['latlon'])
            distp = rate_table(pu, lambda u: (u['band'], u['h'], int(u['km'] // 1000)))
            climp = rate_table(pu, lambda u: (u['band'], u['h']))
            blendp = fit_logistic(train, lambda u: [logit(pv(u)), logit(distp(u))])
            lines += ['', 'Forecast-fair baselines, learned from the previous month (%s) only:' % prev, '',
                      '| model | AUC | Brier | log-loss |', '|---|---:|---:|---:|']
            for name, f in (('VOACAP (this month\'s SSN)', pv), ('climatology from %s' % prev, climp),
                            ('distance table from %s' % prev, distp), ('VOACAP + %s distance table' % prev, blendp)):
                lines.append('| %s | %.3f | %.4f | %.4f |' % (name, auc(test, f), brier(test, f), logloss(test, f)))
        # calibration
        fig = 'reliability_%s_%s.svg' % (month, P['tag'])
        svg_reliability([('VOACAP', reliability_points(test, pv)), ('distance table', reliability_points(test, dist)),
                         ('VOACAP + distance', reliability_points(test, blend))],
                        os.path.join(HERE, fig), 'Calibration, held-out skimmers (SSN %s)' % P['ssn'])
        lines += ['', '![calibration](%s)' % fig, '']
        # raw VOACAP REL calibration at the fitted T, by predicted-probability decile
        lines += ['VOACAP calibration (held-out): predicted P(spotted) vs observed fraction of days', '',
                  '| predicted | observed | skimmer-days |', '|---:|---:|---:|']
        for p, o, n in reliability_points(test, pv):
            lines.append('| %.2f | %.2f | %d |' % (p, o, n))
        # SNR: RBN-reported dB vs VOACAP median SNR (units with spots)
        diffs = []
        pairs = []
        for u in units:
            if u['db']:
                med = sorted(u['db'])[len(u['db']) // 2]
                diffs.append(med - u['row'][1])
                pairs.append((u['row'][1], med))
        if pairs:
            diffs.sort()
            mx = sum(a for a, _ in pairs) / len(pairs)
            my = sum(b for _, b in pairs) / len(pairs)
            cov = sum((a - mx) * (b - my) for a, b in pairs)
            vx = sum((a - mx) ** 2 for a, _ in pairs)
            vy = sum((b - my) ** 2 for _, b in pairs)
            r = cov / math.sqrt(vx * vy) if vx and vy else float('nan')
            lines += ['', 'SNR when heard: RBN-reported dB minus VOACAP median SNR (dB-Hz): median %.1f dB, '
                      'IQR %.1f..%.1f dB over %d units; correlation r = %.2f.'
                      % (diffs[len(diffs) // 2], diffs[len(diffs) // 4], diffs[3 * len(diffs) // 4], len(diffs), r),
                      'RBN only reports SNR when a spot is decoded, so this sample is conditioned on reception '
                      '(biased toward strong signals at the margins).', '']
    open(os.path.join(HERE, 'REPORT_%s.md' % month), 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
