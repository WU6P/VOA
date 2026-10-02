// node tools/jsarea.mjs file.voa [--dump dump.txt] -> prints JSON {decks, vg}
import fs from 'fs';
import path from 'path';
import { runArea } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
const a = process.argv.slice(2);
let dump = null;
const i = a.indexOf('--dump');
if (i >= 0) { dump = a[i + 1]; a.splice(i, 2); }
const file = a[0];
// fuzz-generated antennas live in the oracle's antenna tree (ref/home_r8/.../fz)
const data = loadData();
const fzDir = new URL('../ref/home_r8/itshfbc/antennas/fz/', import.meta.url);
const extra = {};
if (fs.existsSync(fzDir)) for (const f of fs.readdirSync(fzDir)) extra['fz/' + f] = fs.readFileSync(new URL(f, fzDir), 'latin1');
const r = runArea(fs.readFileSync(file, 'latin1'), path.basename(file),
  { data: { ...data, antennas: { ...data.antennas, ...extra } }, dump: !!dump, inverse: a.includes('--inverse') });
if (dump) fs.writeFileSync(dump, r.dump);
process.stdout.write(JSON.stringify({ decks: r.decks, vg: r.vg.map((v) => [v.name, v.text]) }));
