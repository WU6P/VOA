// Runs the engine off the main thread.  Messages:
//   {id, kind:'init'}                     -> {id, antennas:[[key, title]]}
//   {id, kind:'p2p', deck}                -> {id, out, hours}
//   {id, kind:'area', voa, name}          -> {id, frame:[n,name,text]} per .vgN, then
//                                            {id, decks, vg:[[name,text]], stopped}
import { runDeck, runArea } from '../engine/voacap.js';
import { hourCollector } from './decks.js';

let data = null;
async function load() {
  if (data) return data;
  const get = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); });
  const [coeffs, antennas] = await Promise.all([get('../data/coeffs.json'), get('../data/antennas.json')]);
  data = { coeffs, antennas };
  return data;
}

self.onmessage = async (ev) => {
  const m = ev.data;
  try {
    const d = await load();
    if (m.kind === 'init') {
      const list = Object.keys(d.antennas).sort().map((k) => {
        const first = d.antennas[k].split('\n')[0].replace(/\r/g, '');
        const title = (first.includes(':') ? first.slice(first.indexOf(':') + 1) : first).trim();
        return [k, title];
      });
      self.postMessage({ id: m.id, antennas: list });
    } else if (m.kind === 'p2p') {
      const h = hourCollector();
      const t0 = performance.now();
      const r = runDeck(m.deck, { data: d, onHour: h.onHour });
      self.postMessage({ id: m.id, out: r.out, hours: h.rows, ms: performance.now() - t0 });
    } else if (m.kind === 'area') {
      const t0 = performance.now();
      // each finished .vgN goes back at once, so a 24-hour animation fills in as it runs
      const r = runArea(m.voa, m.name, { data: d,
        onVg: (n, name, text) => self.postMessage({ id: m.id, frame: [n, name, text] }) });
      self.postMessage({ id: m.id, decks: r.decks, vg: r.vg.map((v) => [v.name, v.text]), stopped: r.stopped,
        ms: performance.now() - t0 });
    }
  } catch (e) {
    self.postMessage({ id: m.id, error: String((e && e.message) || e) });
  }
};
