// The offline single-file build (tools/build_single.mjs) bundles the engine
// into one classic script.  Run that bundle, as the page's worker would, on
// golden cases and require the same bytes the Fortran produced.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { workerSource } from '../tools/build_single.mjs';
import { golden, textDiff } from './golden_lib.mjs';

function bundledWorker() {
  const self = { onmessage: null, postMessage: null };
  new Function('self', workerSource())(self);
  let seq = 0;
  return (msg, onFrame) => new Promise((res) => {
    const id = ++seq;
    self.postMessage = (d) => { if (d.id !== id) return; if (d.frame) { if (onFrame) onFrame(d.frame); } else res(d); };
    self.onmessage({ data: { ...msg, id } });
  });
}

test('bundled engine = golden Fortran output (plain decks and area runs)', async () => {
  const call = bundledWorker();
  const init = await call({ kind: 'init' });
  assert.ok(init.antennas.length > 50);
  const decks = golden.cases.filter((c) => c.kind === 'deck' && !c.antennas && !c.mode && !c.cirafGo).slice(0, 25);
  const areas = golden.cases.filter((c) => c.kind === 'area' && !c.inverse && !c.mode && !c.layout).slice(0, 4);
  const diffs = [];
  for (const c of decks) {
    const r = await call({ kind: 'p2p', deck: c.deck });
    const d = r.error ? r.error : textDiff('voacapx.out', c.expect.out, r.out);
    if (d) diffs.push(`${c.id}: ${d}`);
  }
  for (const c of areas) {
    const frames = [];
    const r = await call({ kind: 'area', voa: c.voa, name: c.name }, (f) => frames.push(f));
    const vg = r.vg.map((v) => v[1]);
    while (vg.length && vg[vg.length - 1] == null) vg.pop();
    if (JSON.stringify(vg) !== JSON.stringify(c.expect.vg)) diffs.push(`${c.id}: .vg differs`);
    if (frames.length !== r.vg.filter((v) => v[1] !== null).length) diffs.push(`${c.id}: ${frames.length} frames`);
  }
  assert.ok(decks.length >= 20 && areas.length >= 3, `${decks.length} decks, ${areas.length} areas`);
  assert.deepEqual(diffs, []);
});
