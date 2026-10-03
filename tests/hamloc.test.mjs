// web/hamloc.js must answer exactly what hamcore/locate.py answers
// (tests/hamloc_golden.json, written by tools/sync_hamcore.py).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { setHamData, locateCall, maidenToLatLon, parseStation } from '../web/hamloc.js';

const rd = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), 'utf8'));
const G = rd('./hamloc_golden.json');
setHamData(rd('../web/ham/dxcc.json'), rd('../web/ham/itu.json'));

test(`locate_call: ${G.calls.length} callsigns match hamcore ${G.hamcore}`, () => {
  const bad = [];
  for (const [call, want] of G.calls) {
    const got = locateCall(call);
    if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(`${call}: hamcore ${JSON.stringify(want)} js ${JSON.stringify(got)}`);
  }
  assert.deepEqual(bad.slice(0, 10), []);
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
