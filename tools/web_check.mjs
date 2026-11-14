// Functional check of the web page in headless Chrome (the CDP helpers in
// tools/lib/ are vendored from ../clickthrough; Chrome is found on macOS and
// Linux, or set CHROME=/path/to/chrome).  Serves the repo on a free port, then
// drives the locators, mode/band presets, a point-to-point run and a 24-hour
// area animation, and checks what the page shows.
//
//     node tools/web_check.mjs
//     node tools/web_check.mjs --url file://$PWD/dist/voacap.html[?inpage=1]
import { Browser, sleep } from './lib/cdp.mjs';
import { serveStatic } from './lib/serve.mjs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
// node tools/web_check.mjs [--url URL]   (default: serve the repo, open /web/)
const ui = process.argv.indexOf('--url');
const srv = ui > 0 ? { url: null, close: () => {} } : await serveStatic(root);
const target = ui > 0 ? process.argv[ui + 1] : null;
const browser = await Browser.launch();
const page = await browser.newPage();
const errors = [];
page.on((m) => {
  if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value ?? a.description).join(' '));
});
await page.send('Runtime.enable');
await page.send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
await page.send('Page.navigate', { url: target || srv.url + '/web/' });
const until = async (expr, ms = 60000) => {
  for (let t = 0; t < ms; t += 200) { if (await page.eval(`return !!(${expr});`).catch(() => false)) return true; await sleep(200); }
  throw new Error('timed out waiting for ' + expr);
};
let fails = 0;
const ok = (cond, what) => { console.log((cond ? 'ok   ' : 'FAIL ') + what); if (!cond) fails++; };
await until("document.querySelector('select[name=tant]') && document.querySelector('select[name=tant]').options.length > 10");

const single = /voacap\.html/.test(target || ''), inpage = /inpage=1/.test(target || '');

// this month by default; the offline link (not in the one-file copy); the accuracy note
let r = await page.eval(`return { m: document.querySelector('#f-p2p').elements.month.value, am: document.querySelector('#f-area').elements.month.value,
  y: document.querySelector('#f-p2p').elements.year.value, link: !!document.querySelector('header a[href*="releases/download/offline/voacap.html"]'),
  head: document.querySelector('header p').textContent, acc: document.querySelector('#accuracy').textContent };`);
const now = new Date();
ok(r.m === String(now.getUTCMonth() + 1) && r.am === r.m && r.y === String(now.getUTCFullYear()), `default month/year = this month (${r.m}/${r.y})`);
ok(single ? !r.link && /one-file copy/.test(r.head) : r.link, single ? 'one-file copy says so, no download link' : 'download-as-one-file link');
ok(/AUC of 0\.77/.test(r.acc) && /0\.86/.test(r.acc), 'accuracy note on the page');

// locators: callsign, grid, lat/lon, nonsense
const setLoc = (form, name, v) => page.eval(`const i = document.querySelector('#${form} input[name=${name}]');
  i.value = ${JSON.stringify(v)}; i.dispatchEvent(new Event('change')); await new Promise(r => setTimeout(r, 600));
  const f = i.form, p = '${name[0]}';
  return { lat: f.elements[p + 'lat'].value, lon: f.elements[p + 'lon'].value, name: f.elements[p + 'name'].value,
    note: document.querySelector('#${form} .locnote[data-for=${name}]').textContent,
    err: document.querySelector('#${form} .locnote[data-for=${name}]').classList.contains('err') };`);
r = await setLoc('f-p2p', 'rloc', 'JA1XYZ');
ok(!r.err && Math.abs(r.lat - 35.7) < 2 && Math.abs(r.lon - 139.7) < 3 && /Japan/.test(r.note) && r.name === 'JA1XYZ', `callsign JA1XYZ -> ${r.lat}, ${r.lon} "${r.note}"`);
r = await setLoc('f-p2p', 'tloc', 'CM87xi');
ok(!r.err && Math.abs(+r.lat - 37.35) < 0.1 && Math.abs(+r.lon + 122.04) < 0.1, `grid CM87xi -> ${r.lat}, ${r.lon} "${r.note}"`);
r = await setLoc('f-p2p', 'tloc', '37.34, -121.89');
ok(!r.err && +r.lat === 37.34 && +r.lon === -121.89, `lat,lon -> ${r.lat}, ${r.lon}`);
r = await setLoc('f-p2p', 'rloc', 'not a place');
ok(r.err, `nonsense rejected: "${r.note}"`);
await setLoc('f-p2p', 'rloc', 'JA1XYZ');

// a latitude typed after a locator survives the submit (the locator is not re-applied)
r = await page.eval(`const f = document.querySelector('#f-p2p');
  f.elements.tlat.value = '37.9'; f.elements.reqSnr.value = '';
  f.querySelector('button[type=submit]').click(); await new Promise(r => setTimeout(r, 400));
  const s = document.querySelector('#s-p2p');
  const out = { tlat: f.elements.tlat.value, s: s.textContent, err: s.classList.contains('err') };
  f.elements.reqSnr.value = '48'; f.elements.tlat.value = '37.34';
  return out;`);
ok(r.tlat === '37.9' && r.err && /SNR/.test(r.s), `edited latitude kept (${r.tlat}); empty SNR rejected: "${r.s}"`);
r = await setLoc('f-p2p', 'tloc', 'CM87xi12');
ok(!r.err && /grid CM87xi12/.test(r.note) && Math.abs(+r.lat - 37.35) < 0.05, `8-char grid -> ${r.lat}, ${r.lon} "${r.note}"`);
await setLoc('f-p2p', 'tloc', '37.34, -121.89');

// presets: FT8 + 20/40/30 m
r = await page.eval(`const f = document.querySelector('#f-p2p');
  f.querySelector('[data-mode=ft8]').click();
  for (const b of ['40', '30', '20']) f.querySelector('[data-band="' + b + '"]').click();
  return { snr: f.elements.reqSnr.value, freqs: f.elements.freqs.value, basis: f.querySelector('.modebasis').textContent };`);
ok(r.snr === '13' && r.freqs === '7.074 10.136 14.074' && /WSJT-X/.test(r.basis), `FT8 40/30/20 -> SNR ${r.snr}, freqs "${r.freqs}"`);
r = await page.eval(`const f = document.querySelector('#f-p2p');
  f.querySelector('[data-mode=ssb]').click();
  return { snr: f.elements.reqSnr.value, freqs: f.elements.freqs.value, b30: f.querySelector('[data-band="30"]').disabled };`);
ok(r.snr === '48' && r.freqs === '7.15 14.25' && r.b30, `SSB drops 30 m -> SNR ${r.snr}, freqs "${r.freqs}"`);

// point-to-point run
r = await page.eval(`document.querySelector('#f-p2p button[type=submit]').click(); return true;`);
await until("/Done in/.test(document.querySelector('#s-p2p').textContent) || document.querySelector('#s-p2p').classList.contains('err')");
r = await page.eval(`return { s: document.querySelector('#s-p2p').textContent, rows: document.querySelectorAll('#heat tbody tr').length,
  out: document.querySelector('#out').textContent };`);
const freqRow = (r.out.split('\n').find((l) => / FREQ$/.test(l)) || '');
ok(r.rows === 24 && /JA1XYZ/.test(r.out) && /\b7\.[12]\s+14\.[23]\b/.test(freqRow), `p2p run: ${r.rows} hour rows, FREQ row "${freqRow.trim()}", "${r.s}"`);

// area: 24-hour animation on a 21x21 grid
await page.eval(`document.querySelector('#t-area').click(); return true;`);
r = await page.eval(`const f = document.querySelector('#f-area');
  f.querySelector('[data-mode=cw]').click(); f.querySelector('[data-band="20"]').click();
  f.elements.grid.value = '21'; f.elements.anim.checked = true;
  f.querySelector('button[type=submit]').click();
  return { freq: f.elements.freq.value, snr: f.elements.reqSnr.value };`);
ok(r.freq === '14.03' && r.snr === '38', `area CW 20 m -> ${r.freq} MHz, SNR ${r.snr}`);
await until("/hours in/.test(document.querySelector('#s-area').textContent) || document.querySelector('#s-area').classList.contains('err')", 180000);
r = await page.eval(`return { s: document.querySelector('#s-area').textContent, hidden: document.querySelector('#anim').hidden,
  max: document.querySelector('#hour').max, lbl: document.querySelector('#hourlbl').textContent,
  shown: getComputedStyle(document.querySelector('#anim')).display };`);
ok(r.max === '24' && !r.hidden && r.shown !== 'none' && r.lbl === '01 UT', `animation: ${r.max} frames, label ${r.lbl}, "${r.s}"`);
r = await page.eval(`const sl = document.querySelector('#hour'); sl.value = '13'; sl.dispatchEvent(new Event('input'));
  const a = document.querySelector('#hourlbl').textContent;
  document.querySelector('#play').click(); await new Promise(r => setTimeout(r, 1600));
  const b = document.querySelector('#hourlbl').textContent; document.querySelector('#play').click();
  const c = document.querySelector('#map').getContext('2d').getImageData(380, 200, 1, 1).data;
  return { a, b, px: [...c] };`);
ok(r.a === '13 UT' && r.b !== '13 UT', `slider -> ${r.a}, play advanced to ${r.b}`);
r = await page.eval(`const f = document.querySelector('#f-area'); f.elements.anim.checked = false; f.elements.hour.value = '22';
  f.querySelector('button[type=submit]').click(); await new Promise(r => setTimeout(r, 200));
  return true;`);
await until("/points in/.test(document.querySelector('#s-area').textContent) && !/hours/.test(document.querySelector('#s-area').textContent)", 60000);
r = await page.eval(`return { hidden: document.querySelector('#anim').hidden, shown: getComputedStyle(document.querySelector('#anim')).display };`);
ok(r.hidden && r.shown === 'none', 'single-hour run hides the animation bar');

// Cancel a slow 24-hour run after its first hour (not in the in-page engine: it blocks the page while it runs)
if (!inpage) {
  await page.eval(`const f = document.querySelector('#f-area'); f.elements.grid.value = '91'; f.elements.anim.checked = true;
    f.querySelector('button[type=submit]').click(); return true;`);
  await until("!document.querySelector('#cancel-area').hidden && /Hour [1-9]/.test(document.querySelector('#s-area').textContent)", 120000);
  r = await page.eval(`document.querySelector('#cancel-area').click(); await new Promise(r => setTimeout(r, 300));
    return { s: document.querySelector('#s-area').textContent, btn: document.querySelector('#f-area button[type=submit]').disabled,
      cancel: document.querySelector('#cancel-area').hidden, max: document.querySelector('#hour').max,
      shown: getComputedStyle(document.querySelector('#cancel-area')).display };`);
  ok(/Cancelled after \d+ of 24 hours/.test(r.s) && !r.btn && r.cancel && r.shown === 'none' && +r.max >= 1 && +r.max < 24,
    `cancel: "${r.s}", ${r.max} hours kept`);
  // the fresh worker still runs: a quick single-hour map, then a point-to-point run
  await page.eval(`const f = document.querySelector('#f-area'); f.elements.grid.value = '21'; f.elements.anim.checked = false;
    f.querySelector('button[type=submit]').click(); return true;`);
  await until("/points in/.test(document.querySelector('#s-area').textContent)", 60000);
  await page.eval(`document.querySelector('#f-p2p button[type=submit]').click(); return true;`);
  await until("/Done in/.test(document.querySelector('#s-p2p').textContent) || document.querySelector('#s-p2p').classList.contains('err')");
  r = await page.eval(`return [document.querySelector('#s-area').textContent, document.querySelector('#s-p2p').textContent];`);
  ok(/points in/.test(r[0]) && /Done in/.test(r[1]), `after cancel the engine still runs: "${r[0].slice(0, 40)}", "${r[1]}"`);
}

// links that pre-fill the forms
await page.send('Page.navigate', { url: (target || srv.url + '/web/').split('?')[0]
  + '?tloc=CM97&rloc=G4ABC&month=11&ssn=105&mode=cw&bands=40,20,15&tab=p2p' + (/inpage=1/.test(target || '') ? '&inpage=1' : '') });
await until("document.querySelector('#f-p2p .locnote[data-for=rloc]').textContent.length > 0");
r = await page.eval(`const f = document.querySelector('#f-p2p');
  return { tlat: f.elements.tlat.value, rname: f.elements.rname.value, month: f.elements.month.value, ssn: f.elements.ssn.value,
    snr: f.elements.reqSnr.value, freqs: f.elements.freqs.value, note: f.querySelector('.locnote[data-for=rloc]').textContent,
    amonth: document.querySelector('#f-area').elements.month.value };`);
ok(r.tlat === '37.5' && r.rname === 'G4ABC' && /England/.test(r.note) && r.month === '11' && r.amonth === '11' && r.ssn === '105'
  && r.snr === '38' && r.freqs === '7.03 14.03 21.03', `prefill link: ${JSON.stringify(r)}`);

ok(errors.length === 0, 'no page errors' + (errors.length ? ': ' + errors.slice(0, 3).join(' | ') : ''));
await browser.close();
srv.close();
console.log(fails ? `${fails} FAILED` : 'all passed');
process.exit(fails ? 1 : 0);
