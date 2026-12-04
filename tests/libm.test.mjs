// engine/libm.js must answer exactly what V8's ieee754.cc built without FMA
// contraction answers (the Fortran oracle's math), on every platform:
// tests/libm_golden.json.gz, written by tools/v8math/libm_golden.py.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';
import * as L from '../engine/libm.js';

const G = JSON.parse(gunzipSync(readFileSync(new URL('./libm_golden.json.gz', import.meta.url))).toString('utf8'));
const dv = new DataView(new ArrayBuffer(8));
const num = (h) => { dv.setBigUint64(0, BigInt('0x' + h)); return dv.getFloat64(0); };
const bits = (v) => { dv.setFloat64(0, v); return dv.getBigUint64(0).toString(16).padStart(16, '0'); };
const isNaNBits = (h) => ((BigInt('0x' + h) >> 52n) & 0x7ffn) === 0x7ffn && (BigInt('0x' + h) & ((1n << 52n) - 1n)) !== 0n;

const byFn = {};
for (const row of G.cases) (byFn[row[0]] ??= []).push(row);

for (const [f, rows] of Object.entries(byFn)) {
  test(`${f}: ${rows.length} inputs bit-identical to ieee754.cc`, () => {
    const bad = [];
    for (const [, x, y, want] of rows) {
      const got = bits(f === 'pow' || f === 'atan2' ? L[f](num(x), num(y)) : L[f](num(x)));
      if (got !== want && !(isNaNBits(got) && isNaNBits(want))) bad.push(`${f}(${x}${f === 'pow' || f === 'atan2' ? ', ' + y : ''}) = ${got}, C ${want}`);
    }
    assert.deepEqual(bad.slice(0, 5), []);
  });
}

test('the engine calls libm.js, not Math, for these functions', () => {
  const dir = new URL('../engine/', import.meta.url);
  const rx = /\bMath\.(sin|cos|tan|exp|log10|log|pow|atan2|atan|asin|acos)\b/;
  for (const f of ['antenna', 'area', 'ccir', 'fortran', 'input', 'ioncap', 'ionos', 'longpath', 'luffy', 'modes',
    'muf', 'mufes', 'noise', 'output', 'output2', 'plots', 'relbil', 'voacap', 'batch', 'ciraf', 'state', 'cplx', 'blkdat']) {
    const src = readFileSync(new URL(f + '.js', dir), 'utf8').replace(/\/\/.*$/gm, '');
    assert.ok(!rx.test(src), `engine/${f}.js uses ${(src.match(rx) || [''])[0]}`);
  }
});
