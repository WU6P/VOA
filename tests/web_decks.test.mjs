// The web form's deck builders must produce input the engine (and so the
// Fortran) accepts, with every field landing in the column DECRED reads.
import assert from 'node:assert/strict';
import { readFmt } from '../engine/fortran.js';
import { runDeck, runArea } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
import { p2pDeck, areaVoa, parseVg, hourCollector, validate, BANDS, MODES, bandFreqs } from '../web/decks.js';

const data = loadData();
const base = { tname: 'W6 TEST', rname: 'JA TEST', tlat: 37.4, tlon: -122.1, rlat: 35.7, rlon: 139.7,
  month: 10, year: 2026, ssn: 120, noise: 145, minAngle: 3, reqRel: 90, reqSnr: 48, power: 0.1,
  tant: 'samples/sample.23', rant: 'default/swwhip.voa', tbeam: 302.5, freqs: [7.1, 14.1, 21.1, 28.4], method: 30 };
let n = 0;
const t = (name, fn) => { fn(); n++; console.log('ok', name); };

t('p2p deck fields land in DECRED columns', () => {
  const d = p2pDeck(base).split('\n');
  const ant = d.find((l) => l.startsWith('ANTENNA       1'));
  const v = readFmt(ant, '(10X,4I5,f10.3,1x,a21,1x,f5.1,f10.4)', 8);
  assert.equal(v[5], 'samples/sample.23    ');
  assert.equal(v[6], 302.5);
  assert.equal(v[7], 0.1);
  const cir = readFmt(d.find((l) => l.startsWith('CIRCUIT')), '(10X,F5.2,A1,3(F9.2,A1),4X,I5)', 9);
  assert.deepEqual(cir.slice(0, 8), [37.4, 'N', 122.1, 'W', 35.7, 'N', 139.7, 'E']);
});

t('p2p runs and the hour collector sees 24 hours x 4 freqs', () => {
  const h = hourCollector();
  const r = runDeck(p2pDeck(base), { data, onHour: h.onHour });
  assert.match(r.out, /METHOD 30/);
  assert.equal(h.rows.length, 24);
  assert.equal(h.rows[0].f.length, 4);
  for (const row of h.rows) for (const c of row.f) assert.ok(c.rel >= 0 && c.rel <= 1);
});

t('onHour observer does not change the output', () => {
  const a = runDeck(p2pDeck(base), { data }).out;
  const b = runDeck(p2pDeck(base), { data, onHour: hourCollector().onHour }).out;
  assert.equal(a, b);
});

t('area .voa runs through AREAMAP and parses', () => {
  const p = { ...base, hour: 18, freq: 14.1, grid: 7, range: 6000 };
  const r = runArea(areaVoa(p), 'web.voa', { data });
  assert.equal(r.decks.length, 1);
  const area = r.decks[0].split('\n').find((l) => l.startsWith('AREA'));
  assert.deepEqual(readFmt(area, '(10x,6F10.0,3i5)', 9), [37.4, -122.1, -6000, 6000, -6000, 6000, 7, 7, 0]);
  const g = parseVg(r.vg[0].text);
  assert.equal(g.nx, 7);
  assert.equal(g.cells.length, 49);
  for (const c of g.cells) assert.ok(c.v.REL >= 0 && c.v.REL <= 1 && Number.isFinite(c.v.SNR));
});

t('24-hour area .voa gives 24 plots, one per hour, streamed through onVg', () => {
  const p = { ...base, hours: Array.from({ length: 24 }, (_, i) => i + 1), freq: 14.1, grid: 5, range: 6000 };
  const seen = [];
  const r = runArea(areaVoa(p), 'web.voa', { data, onVg: (n, name) => seen.push([n, name]) });
  assert.equal(r.decks.length, 24);
  r.decks.forEach((d, k) => assert.ok(d.includes(`TIME      ${String(k + 1).padStart(5)}${String(k + 1).padStart(5)}`), 'hour ' + (k + 1)));
  assert.deepEqual(seen.map((x) => x[0]), Array.from({ length: 24 }, (_, i) => i + 1));
  assert.equal(seen[23][1], 'web.vg24');
  // the single-hour plot for hour 7 is the same as the 7th plot of the day
  const one = runArea(areaVoa({ ...p, hours: undefined, hour: 7 }), 'web.voa', { data });
  assert.equal(one.vg[0].text, r.vg[6].text);
});

t('band and mode presets', () => {
  assert.deepEqual(bandFreqs(['40', '30', '20'], 'ft8'), [7.074, 10.136, 14.074]);
  assert.deepEqual(bandFreqs(['30'], 'ssb'), []);                     // no phone on 30 m
  assert.deepEqual(MODES.map((m) => [m.id, m.snr]), [['cw', 38], ['ssb', 48], ['ft8', 13]]);
  for (const b of BANDS) for (const m of ['cw', 'ssb', 'ft8']) if (b[m] !== null) assert.ok(b[m] >= 2 && b[m] <= 30);
  assert.deepEqual(validate({ ...base, freqs: bandFreqs(BANDS.map((b) => b.band), 'cw') }), []);
});

t('validation', () => {
  assert.deepEqual(validate(base), []);
  assert.ok(validate({ ...base, freqs: [1.5] }).length);
  assert.ok(validate({ ...base, tlat: 95 }).length);
  // empty form fields arrive as NaN; the deck would print NaN and VOACAP would
  // stop after echoing the input
  for (const k of ['reqSnr', 'minAngle', 'reqRel', 'noise', 'year']) assert.ok(validate({ ...base, [k]: NaN }).length, k);
  for (const k of ['reqSnr', 'minAngle', 'reqRel', 'noise']) {
    const h = hourCollector();
    runDeck(p2pDeck({ ...base, [k]: NaN }), { data, onHour: h.onHour });
    assert.equal(h.rows.length, 0, k);
  }
  assert.ok(validate({ ...base, freq: 14.1, hour: NaN, freqs: undefined }).length);
  assert.deepEqual(validate({ ...base, freq: 14.1, hours: [1, 24], freqs: undefined }), []);
  // the edges validate() allows still give a full prediction
  for (const [k, v] of [['minAngle', 0], ['minAngle', 80], ['reqRel', 100], ['reqSnr', -50], ['reqSnr', 150]]) {
    const h = hourCollector();
    runDeck(p2pDeck({ ...base, [k]: v }), { data, onHour: h.onHour });
    assert.equal(h.rows.length, 24, `${k}=${v}`);
  }
});
console.log(`${n} passed`);
