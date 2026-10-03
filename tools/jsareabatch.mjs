// JSON-lines worker: {id, voa, name, dump, antennas} -> {id, decks, vg, dump} | {id, error}
import readline from 'readline';
import { runArea } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
const data = loadData();
const rl = readline.createInterface({ input: process.stdin });
rl.on('line', (line) => {
  const { id, voa, name, dump, antennas, inverse, mode } = JSON.parse(line);
  let res;
  try {
    const d = antennas ? { ...data, antennas: { ...data.antennas, ...antennas } } : data;
    const r = runArea(voa, name, { data: d, dump: !!dump, inverse: !!inverse, absorptionMode: mode || undefined });
    res = { id, decks: r.decks, vg: r.vg.map((v) => [v.name, v.text]), dump: r.dump, ub: r.ub };
  } catch (e) {
    res = { id, error: String(e && e.stack || e) };
  }
  process.stdout.write(JSON.stringify(res) + '\n');
});
