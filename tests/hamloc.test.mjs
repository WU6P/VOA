// web/hamloc.js must answer exactly what hamcore answers: cty.locate_call
// (the page) and locate.locate_call (its fallback)
// (tests/hamloc_golden.json, written by tools/sync_hamcore.py).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { setHamData, locateCall, locateCallDxcc, maidenToLatLon, parseStation } from '../web/hamloc.js';

const rd = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
const G = rd('./hamloc_golden.json');
setHamData(rd('../web/ham/dxcc.json'), rd('../web/ham/itu.json'), rd('../web/ham/cty.json'));

const same = (list, fn) => {
  const bad = [];
  for (const [call, want] of list) {
    const got = fn(call);
    if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(`${call}: hamcore ${JSON.stringify(want)} js ${JSON.stringify(got)}`);
  }
  return bad;
};

test(`cty.locate_call: ${G.calls.length} callsigns match hamcore ${G.hamcore} (cty.dat ${G.cty})`, () => {
  assert.deepEqual(same(G.calls, locateCall).slice(0, 10), []);
  assert.ok(G.calls.filter(([, r]) => r.src === 'cty').length > G.calls.length * 0.9);
});

test(`locate.locate_call fallback: ${G.calls_dxcc.length} callsigns match hamcore`, () => {
  assert.deepEqual(same(G.calls_dxcc, locateCallDxcc).slice(0, 10), []);
});

test('cty.dat splits the ARRL table folds into a parent', () => {
  const e = (c) => locateCall(c).entity;
  assert.equal(e('NP4A'), 'Puerto Rico');
  assert.equal(e('T42A'), 'Cuba');
  assert.equal(e('KG6ABC'), 'United States of America');
  assert.equal(e('VK9XX'), 'Christmas I.');
  assert.equal(locateCall('VE2IM').cq, 2);
  assert.match(parseStation('NP4A').what, /Puerto Rico/);
});

test('maiden_to_latlon matches hamcore', () => {
  for (const [g, want] of G.grids) assert.deepEqual(maidenToLatLon(g), want, g);
});

test('parseStation agrees with hamcore parse_qth on grids and positions', () => {
  for (const [q, want] of G.qth) {
    const r = parseStation(q);
    if (want === null) assert.ok(r.error || /^[A-Za-z0-9/]+$/.test(q), q);   // parse_qth has no callsigns
    else assert.deepEqual([r.lat, r.lon], want, q);
  }
});

test('parseStation resolves callsigns and rejects nonsense', () => {
  assert.match(parseStation('wu6p').what, /United States.*call-area/);
  assert.deepEqual([parseStation('WU6P').lat, parseStation('WU6P').lon], [37.0, -120.0]);
  assert.match(parseStation('KH6LC').what, /Hawaii/);
  assert.ok(parseStation('hello world').error);
  assert.ok(parseStation('95, 10').error);
  assert.ok(parseStation('').error);
});

test('8-character grids are grids, not callsigns', () => {
  // CM87xi spans 122.0833-122.0000 W, 37.3333-37.375 N; extended square 12 is
  // its 2nd column (of 10) and 3rd row
  const r = parseStation('CM87xi12');
  assert.ok(!r.error && /^grid CM87xi12/.test(r.what), r.what);
  assert.ok(Math.abs(r.lon - (-122 - 1 / 12 + 1 * (2 / 240) + 1 / 240)) < 1e-12, String(r.lon));
  assert.ok(Math.abs(r.lat - (37 + 8 / 24 + 2 * (1 / 240) + 0.5 / 240)) < 1e-12, String(r.lat));
  // averaging all 100 extended squares gives the 6-character centre
  let la = 0, lo = 0;
  for (let i = 0; i < 10; i++) for (let j = 0; j < 10; j++) { const q = parseStation(`FN31pr${i}${j}`); la += q.lat; lo += q.lon; }
  const c = maidenToLatLon('FN31pr');
  assert.ok(Math.abs(la / 100 - c[0]) < 1e-9 && Math.abs(lo / 100 - c[1]) < 1e-9);
});
