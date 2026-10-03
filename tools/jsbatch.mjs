// Persistent JS runner: reads JSON lines {id, deck, dump?} on stdin,
// writes JSON lines {id, out, dump, error} on stdout.
import { createInterface } from 'node:readline';
import { runDeck } from '../engine/voacap.js';
import { loadData } from '../engine/data_node.js';
const data = loadData();
const rl = createInterface({ input: process.stdin });
rl.on('line', (line) => {
  const { id, deck, dump, antennas, mode } = JSON.parse(line);
  let res;
  try {
    const d = antennas ? { ...data, antennas: { ...data.antennas, ...antennas } } : data;
    const r = runDeck(deck, { data: d, dump: !!dump, absorptionMode: mode || undefined });
    res = { id, out: r.out, dump: r.dump, fort99: r.fort99, fort16: r.fort16, crashed: r.crashed, ub: r.ub };
  } catch (e) {
    res = { id, error: String(e && e.stack || e) };
  }
  process.stdout.write(JSON.stringify(res) + '\n');
});
