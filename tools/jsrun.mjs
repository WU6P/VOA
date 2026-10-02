// node tools/jsrun.mjs deck.dat [--dump file] [--stop TAGPREFIX] > out
import { readFileSync, writeFileSync } from 'node:fs';
import { runDeck } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
const a = process.argv.slice(2);
const opt = (k) => { const i = a.indexOf(k); if (i < 0) return null; const v = a[i + 1]; a.splice(i, 2); return v; };
const dump = opt('--dump'), stop = opt('--stop');
const r = runDeck(readFileSync(a[0], 'latin1'), {
  data: loadData(), dump: !!dump,
  stopAfter: stop ? (tag) => tag.startsWith(stop) : null,
});
if (dump) writeFileSync(dump, r.dump);
process.stdout.write(r.out);
