// Golden-file parity tests: run the JS engine on the inputs stored in
// tests/golden/golden.json.gz and compare with what the Fortran produced
// (tools/make_golden.py).  No Fortran is needed to run them.
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import { createHash } from 'node:crypto';
import { runDeck, runArea, runBatch, runAreaBatch } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';

export const golden = JSON.parse(gunzipSync(readFileSync(new URL('./golden/golden.json.gz', import.meta.url))).toString('utf8'));
const data = loadData();
const withAnts = (extra) => (extra ? { ...data, antennas: { ...data.antennas, ...extra } } : data);
const sha256 = (b) => createHash('sha256').update(b).digest('hex');

// tools/fuzz.py mask_f99: FINDF's SKIP/MAX lines print never-initialised locals
const F99_GARBAGE = /^( SKIP)(.{5})(.{11}.{7}.{8})(.{6})|^( MAX )(.{5})/gm;
export const maskF99 = (t) => (t || '').replace(F99_GARBAGE, (m, g1, g2, g3, g4, g5) => (g1 ? g1 + '?????' + g3 + '??????' : g5 + '?????'));

// tools/make_golden.py digest(): replay the delta dump, hash the variables
// whose value really changed at each checkpoint (NaN == NaN, -0 == 0)
const bits = new DataView(new ArrayBuffer(8));
function canon(v) {
  if (v !== v) return 'nan';
  if (v === 0) return '0';
  bits.setFloat64(0, v, false);
  let s = '';
  for (let i = 0; i < 8; i++) s += bits.getUint8(i).toString(16).padStart(2, '0');
  return s;
}
export function stateDigest(dump) {
  const h = createHash('sha256'), state = new Map();
  let tag = null, delta = new Map();
  const flush = () => {
    if (tag === null) return;
    const changed = [];
    for (const [key, val] of delta) {
      const c = canon(val);
      if ((state.get(key) ?? '0') !== c) { state.set(key, c); changed.push([key, c]); }
    }
    h.update(tag + '\n');
    changed.sort((a, b) => cmpKey(a[0], b[0]));
    for (const [key, c] of changed) h.update(key + ' ' + c + '\n');
  };
  for (const line of dump.split('\n')) {
    if (line.startsWith('# ')) { flush(); tag = line.slice(2).trim(); delta = new Map(); continue; }
    const p = line.split(/\s+/).filter(Boolean);
    if (p.length === 4) delta.set(`${p[0]} ${p[1]} ${parseInt(p[2], 10)}`, parseFloat(p[3].replace('D', 'E')));
  }
  flush();
  return h.digest('hex');
}
function cmpKey(a, b) {                    // Python tuple order (str, str, int)
  const [ab, an, ai] = a.split(' '), [bb, bn, bi] = b.split(' ');
  if (ab !== bb) return ab < bb ? -1 : 1;
  if (an !== bn) return an < bn ? -1 : 1;
  return +ai - +bi;
}

// first difference of two texts, for a readable failure
export function textDiff(what, ref, got) {
  if (ref === got) return null;
  if (ref == null || got == null) return `${what}: ref ${ref == null ? 'absent' : 'present'}, js ${got == null ? 'absent' : 'present'}`;
  const A = ref.split('\n'), B = got.split('\n');
  for (let i = 0; i < Math.max(A.length, B.length); i++) {
    if (A[i] !== B[i]) {
      return `${what} line ${i + 1} of ${A.length}/${B.length}:\n  ref ${JSON.stringify((A[i] ?? '<EOF>').slice(0, 130))}\n  js  ${JSON.stringify((B[i] ?? '<EOF>').slice(0, 130))}`;
    }
  }
  return `${what} differs`;
}

const trimNull = (a) => { const v = [...a]; while (v.length && v[v.length - 1] == null) v.pop(); return v; };

// run one golden case; returns a list of differences (empty = identical)
export function check(c) {
  const e = c.expect, d = [];
  const push = (x) => { if (x) d.push(x); };
  if (c.kind === 'deck') {
    const r = runDeck(c.deck, { data: withAnts(c.antennas), absorptionMode: c.mode || undefined,
      cirafGo: !!c.cirafGo, dump: 'state' in e });
    push(textDiff('voacapx.out', e.out, r.out));
    push(textDiff('fort.99', e.fort99, maskF99(r.fort99)));
    push(textDiff('fort.16', e.fort16, r.fort16));
    push(textDiff('.si', e.si, r.si));
    // undefined behaviour (C.ub): the Fortran state holds stack garbage there
    if ('state' in e && !r.ub.length && stateDigest(r.dump) !== e.state) d.push('state digest differs');
  } else if (c.kind === 'area') {
    const r = runArea(c.voa, c.name, { data, inverse: !!c.inverse, absorptionMode: c.mode || undefined,
      meth: (c.meth || 'calc')[0], areafreq: c.areafreq ?? null, cirafGo: !!c.cirafGo, dump: 'state' in e });
    if (JSON.stringify(r.decks) !== JSON.stringify(e.decks)) push(textDiff('decks', e.decks.join('\f'), r.decks.join('\f')));
    const vg = trimNull(r.vg.map((v) => v.text));
    if (vg.length !== e.vg.length) d.push(`vg files: ref ${e.vg.length}, js ${vg.length}`);
    e.vg.forEach((t, k) => push(textDiff(`.vg${k + 1}`, t, vg[k])));
    if ('state' in e && !r.ub.length && stateDigest(r.dump) !== e.state) d.push('state digest differs');
  } else if (c.kind === 'plot') {
    const r = runDeck(c.deck, { data, plot: c.plot });
    push(textDiff('.out', e.out, r.out));
    push(textDiff('.idx', e.idx, r.plot.idx));
    if (sha256(r.plot.dst) !== e.dst) d.push('.dst bytes differ');
  } else if (c.kind === 'batch') {
    push(textDiff('voacapb.out', e.out, runBatch(c.input, { data }).out));
  } else if (c.kind === 'abatch') {
    const r = runAreaBatch(c.cir, c.files, { data, cirafGo: !!c.cirafGo });
    const vgs = {};
    for (const run of r.runs) for (const v of run.vg) if (v.text !== null) vgs[v.name] = v.text;
    const names = [...new Set([...Object.keys(e.vgs), ...Object.keys(vgs)])].sort();
    for (const n of names) push(textDiff(n, e.vgs[n] ?? null, vgs[n] ?? null));
  } else d.push('unknown kind ' + c.kind);
  return d;
}
