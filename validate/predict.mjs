// VOACAP predictions for every beacon -> skimmer circuit in data/obs_<month>.json.
//   node validate/predict.mjs --month 202609 --ssn 87.6 [--tag pred] [--noise 145]
// Writes data/pred_<month>_<tag>.json: per circuit, per band, per UTC hour
// (0-23): MUF, median SNR (dB-Hz) and its lower/upper decile deviations,
// i.e. what VOACAP's REL is computed from, so detection thresholds can be
// swept afterwards without re-running.
import fs from 'node:fs';
import os from 'node:os';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { fileURLToPath } from 'node:url';

const HERE = new URL('.', import.meta.url);

if (isMainThread) {
  const args = Object.fromEntries(process.argv.slice(2).reduce((a, x, i, v) => (x.startsWith('--') ? [...a, [x.slice(2), v[i + 1]]] : a), []));
  const month = args.month, ssn = parseFloat(args.ssn), tag = args.tag || ('ssn' + args.ssn);
  const noise = parseFloat(args.noise || '145');
  const obs = JSON.parse(fs.readFileSync(new URL(`data/obs_${month}.json`, HERE), 'utf8'));
  const pairs = [...new Set(obs.obs.map((o) => o.b + '|' + o.s))].map((p) => p.split('|'));
  const jobs = pairs.map(([b, s]) => ({ b, s, tx: obs.beacons[b].latlon, rx: obs.skimmers[s].latlon }));
  const n = Math.min(os.cpus().length, 10);
  const chunks = Array.from({ length: n }, (_, i) => jobs.filter((_, k) => k % n === i));
  const t0 = Date.now();
  const results = await Promise.all(chunks.map((chunk) => new Promise((res, rej) => {
    const w = new Worker(fileURLToPath(import.meta.url), {
      workerData: { chunk, month: parseInt(month.slice(4), 10), year: parseInt(month.slice(0, 4), 10), ssn, noise, bands: obs.bands },
    });
    w.on('message', res);
    w.on('error', rej);
  })));
  const pred = Object.assign({}, ...results);
  fs.writeFileSync(new URL(`data/pred_${month}_${tag}.json`, HERE),
    JSON.stringify({ month, ssn, noise, tag, pred }));
  console.log(`${jobs.length} circuits in ${((Date.now() - t0) / 1000).toFixed(1)} s -> data/pred_${month}_${tag}.json`);
} else {
  const { runDeck } = await import('../engine/voacap.js');
  const { loadData } = await import('../engine/data_node.js');
  const { p2pDeck } = await import('../web/decks.js');
  const data = loadData();
  const { chunk, month, year, ssn, noise, bands } = workerData;
  const bandNames = Object.keys(bands);
  const out = {};
  for (const j of chunk) {
    const rows = {};
    const onHour = (S, JT) => {
      if (S.METSET.ITRUN !== 7) return;
      const SO = S.SON, hr = JT % 24;
      bandNames.forEach((bn, i) => {
        const k = i + 1;
        (rows[bn] || (rows[bn] = []))[hr] = [S.MUFS.ALLMUF[S.TIME.IT], SO.SNDB[k], SO.SNRLW[k], SO.SNRUP[k]].map((v) => Math.round(v * 100) / 100);
      });
    };
    const deck = p2pDeck({
      tname: j.b, rname: j.s, tlat: j.tx[0], tlon: j.tx[1], rlat: j.rx[0], rlon: j.rx[1],
      month, year, ssn, noise, minAngle: 3, reqRel: 90, reqSnr: 20, power: 0.1,
      tant: 'default/isotrope', rant: 'default/isotrope', freqs: bandNames.map((b) => bands[b]), method: 30,
    });
    try {
      runDeck(deck, { data, onHour });
      out[j.b + '|' + j.s] = rows;
    } catch (e) {
      out[j.b + '|' + j.s] = { error: String(e.message || e) };
    }
  }
  parentPort.postMessage(out);
}
