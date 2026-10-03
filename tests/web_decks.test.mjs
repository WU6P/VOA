// The web form's deck builders must produce input the engine (and so the
// Fortran) accepts, with every field landing in the column DECRED reads.
import assert from 'node:assert/strict';
import { readFmt } from '../engine/fortran.js';
import { runDeck, runArea } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
import { p2pDeck, areaVoa, parseVg, hourCollector, validate } from '../web/decks.js';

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

t('validation', () => {
  assert.deepEqual(validate(base), []);
  assert.ok(validate({ ...base, freqs: [1.5] }).length);
  assert.ok(validate({ ...base, tlat: 95 }).length);
});
console.log(`${n} passed`);
