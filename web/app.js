import { p2pDeck, areaVoa, parseVg, validate, NOISE, METHODS, BANDS, MODES, bandFreqs } from './decks.js';
import { parseStation, setHamData, hasHamData } from './hamloc.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

// ------------------------------------------------------------ worker RPC
let seq = 0, workerDead = null;
const pending = new Map();
function makeWorker() {
  const w = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
  w.onmessage = (e) => {
    if (w !== worker) return;                  // a cancelled worker's last words
    const p = pending.get(e.data.id);
    if (!p) return;
    if (e.data.frame) { if (p.onFrame) p.onFrame(e.data.frame); return; }   // progress, more to come
    pending.delete(e.data.id);
    p.res(e.data);
  };
  // a worker that fails to load or dies would otherwise leave every call (and
  // its disabled button) waiting forever: answer them, and all later ones, with the error
  w.onerror = (e) => {
    if (e.preventDefault) e.preventDefault();
    if (w !== worker) return;
    workerDead = 'the engine worker failed' + (e && e.message ? ': ' + e.message : '') + '. Reload the page.';
    for (const [id, p] of pending) { pending.delete(id); p.res({ id, error: workerDead }); }
  };
  return w;
}
let worker = makeWorker();
const call = (msg, onFrame = null) => new Promise((res) => {
  const id = ++seq;
  if (workerDead) { res({ id, error: workerDead }); return; }
  pending.set(id, { res, onFrame });
  worker.postMessage({ ...msg, id });
});
/** Stop whatever the engine is doing: the run in progress answers {cancelled}, and a fresh worker takes over. */
function cancelRuns() {
  worker.terminate();
  worker = makeWorker();
  workerDead = null;
  for (const [id, p] of pending) { pending.delete(id); p.res({ id, cancelled: true }); }
}

// ------------------------------------------------------------ tabs
for (const b of $$('nav button')) {
  b.addEventListener('click', () => {
    for (const x of $$('nav button')) x.setAttribute('aria-selected', String(x === b));
    for (const t of $$('.tab')) t.classList.toggle('on', t.id === b.getAttribute('aria-controls'));
    try { localStorage.setItem('voa-tab', b.id); } catch { /* storage unavailable */ }
    if (b.id === 't-area') drawMap();
  });
}

// ------------------------------------------------------------ form helpers
for (const s of $$('select[data-list="noise"]')) {
  s.innerHTML = NOISE.map((n) => `<option value="${n.v}"${n.v === 145 ? ' selected' : ''}>${n.label}</option>`).join('');
}
for (const s of $$('select[data-list="methods"]')) {
  s.innerHTML = METHODS.map((m) => `<option value="${m.v}">${m.label}</option>`).join('');
}
const num = (f, k) => parseFloat(f.elements[k].value);
function common(f) {
  return {
    tname: f.elements.tname.value, tlat: num(f, 'tlat'), tlon: num(f, 'tlon'),
    month: Math.round(num(f, 'month')), ssn: num(f, 'ssn'), power: num(f, 'power'),
    tbeam: num(f, 'tbeam') || 0, tant: f.elements.tant.value, rant: f.elements.rant.value,
    noise: parseInt(f.elements.noise.value, 10), minAngle: num(f, 'minAngle'),
    reqRel: num(f, 'reqRel'), reqSnr: num(f, 'reqSnr'), coeffs: f.elements.coeffs.value,
  };
}
// ------------------------------------------------------------ station locators
// A grid, "lat, lon" or a callsign (hamcore's resolution, web/hamloc.js) fills
// the latitude and longitude fields.  The callsign tables load on first use.
let hamLoad = null;
const loadHam = () => hamLoad || (hamLoad = Promise.all(['ham/dxcc.json', 'ham/itu.json', 'ham/cty.json']
  .map((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u + ': ' + r.status); return r.json(); })))
  .then(([d, i, c]) => setHamData(d, i, c)).catch((e) => { hamLoad = null; throw e; }));
const fmtLL = (lat, lon) => `${Math.abs(lat).toFixed(2)}°${lat >= 0 ? 'N' : 'S'} ${Math.abs(lon).toFixed(2)}°${lon >= 0 ? 'E' : 'W'}`;
async function applyLocator(inp, force = true) {
  const f = inp.form, pre = inp.name[0], note = $(`.locnote[data-for="${inp.name}"]`, f);
  const txt = inp.value.trim();
  if (!force && txt && txt === inp.dataset.applied) return true;   // already applied: keep later lat/lon/name edits
  note.classList.remove('err');
  delete inp.dataset.applied;
  if (!txt) { note.textContent = ''; return true; }
  let r = parseStation(txt);
  if (r.error === 'callsign data not loaded') {
    try { await loadHam(); } catch (e) { r = { error: 'could not load callsign data (' + e.message + ')' }; }
    if (hasHamData()) r = parseStation(txt);
  }
  if (r.error) { note.textContent = r.error; note.classList.add('err'); return false; }
  f.elements[pre + 'lat'].value = +r.lat.toFixed(4);
  f.elements[pre + 'lon'].value = +r.lon.toFixed(4);
  if (r.what !== 'position') f.elements[pre + 'name'].value = txt.toUpperCase().slice(0, 20);
  note.textContent = `${r.what}: ${fmtLL(r.lat, r.lon)}`;
  inp.dataset.applied = txt;
  if (f.id === 'f-area') drawMap();
  return true;
}
for (const inp of $$('input[name$="loc"]')) {
  inp.addEventListener('change', () => applyLocator(inp));
  inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); applyLocator(inp); } });
}
const applyLocators = async (f) => (await Promise.all($$('input[name$="loc"]', f).map((i) => applyLocator(i, false)))).every(Boolean);

// ------------------------------------------------------------ mode and band presets
function presets(f) {
  const modesEl = $('[data-modes]', f), bandsEl = $('[data-bands]', f), basis = $('.modebasis', f);
  const multi = bandsEl.dataset.bands === 'multi';
  const freqEl = multi ? f.elements.freqs : f.elements.freq;
  let mode = null, bands = new Set();
  modesEl.innerHTML = MODES.map((m) => `<button type="button" data-mode="${m.id}" aria-pressed="false">${m.label}</button>`).join('');
  bandsEl.innerHTML = BANDS.map((b) => `<button type="button" data-band="${b.band}" aria-pressed="false">${b.band}</button>`).join('');
  const sync = () => {
    for (const b of $$('[data-mode]', modesEl)) b.setAttribute('aria-pressed', String(b.dataset.mode === mode));
    for (const b of $$('[data-band]', bandsEl)) {
      b.setAttribute('aria-pressed', String(bands.has(b.dataset.band)));
      b.disabled = mode !== null && BANDS.find((x) => x.band === b.dataset.band)[mode] === null;
    }
    const m = MODES.find((x) => x.id === mode);
    basis.textContent = m ? `Required SNR ${m.basis}.` : '';
  };
  const fill = () => {
    const fr = bandFreqs([...bands], mode || 'cw');
    if (multi) freqEl.value = fr.join(' ');
    else if (fr.length) freqEl.value = fr[0];
  };
  modesEl.addEventListener('click', (e) => {
    const b = e.target.closest('[data-mode]');
    if (!b) return;
    mode = b.dataset.mode;
    f.elements.reqSnr.value = MODES.find((x) => x.id === mode).snr;
    for (const k of [...bands]) if (BANDS.find((x) => x.band === k)[mode] === null) bands.delete(k);
    if (bands.size) fill();
    sync();
  });
  bandsEl.addEventListener('click', (e) => {
    const b = e.target.closest('[data-band]');
    if (!b || b.disabled) return;
    const k = b.dataset.band;
    if (multi) { if (bands.has(k)) bands.delete(k); else bands.add(k); } else bands = new Set([k]);
    fill();
    sync();
  });
  f.elements.reqSnr.addEventListener('input', () => { mode = null; sync(); });   // a typed SNR is custom
  freqEl.addEventListener('input', () => { bands.clear(); sync(); });
  sync();
}
presets($('#f-p2p'));
presets($('#f-area'));

// this month (UT) by default; a ?month=&year= link still overrides it
{
  const now = new Date();
  for (const f of [$('#f-p2p'), $('#f-area')]) {
    f.elements.month.value = now.getUTCMonth() + 1;
    if (f.elements.year) f.elements.year.value = now.getUTCFullYear();
  }
}

function status(id, text, err = false) { const s = $(id); s.textContent = text; s.classList.toggle('err', err); }
function download(name, text) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// ------------------------------------------------------------ point to point
let lastOut = '', lastDeck = '';
$('#f-p2p').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  if (!(await applyLocators(f))) return status('#s-p2p', 'Check the station location.', true);
  const p = { ...common(f), year: num(f, 'year'), rname: f.elements.rname.value, rlat: num(f, 'rlat'), rlon: num(f, 'rlon'),
    freqs: f.elements.freqs.value.split(/[\s,]+/).filter(Boolean).map(Number),
    method: parseInt(f.elements.method.value, 10), longPath: f.elements.path.value === 'L' };
  const errs = validate(p);
  if (errs.length) return status('#s-p2p', errs.join('; '), true);
  const btn = $('button[type=submit]', f);
  btn.disabled = true;
  status('#s-p2p', 'Running…');
  lastDeck = p2pDeck(p);
  const r = await call({ kind: 'p2p', deck: lastDeck });
  btn.disabled = false;
  if (r.cancelled) return status('#s-p2p', 'Cancelled.');
  if (r.error) return status('#s-p2p', 'VOACAP stopped: ' + r.error, true);
  lastOut = r.out;
  $('#dl-out').disabled = false;
  $('#cp-deck').disabled = false;
  $('#out').textContent = r.out.replace(/\f/g, '\n');
  status('#s-p2p', `Done in ${r.ms.toFixed(0)} ms.`);
  heat(r.hours);
});
$('#dl-out').addEventListener('click', () => lastOut && download('voacapx.out', lastOut));
$('#cp-deck').addEventListener('click', async () => {
  if (!lastDeck) return;
  try { await navigator.clipboard.writeText(lastDeck); status('#s-p2p', 'Input deck copied (voacapx.dat).'); }
  catch { download('voacapx.dat', lastDeck); }
});

function relColor(v) {          // 0 → muted red, 1 → green, through amber
  const t = Math.max(0, Math.min(1, v));
  const h = 8 + 112 * t;
  const th = document.documentElement.dataset.theme;
  const dark = th === 'dark' || (th !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches);
  return `hsl(${h} ${dark ? 45 : 60}% ${dark ? 30 + 8 * t : 88 - 22 * t}%)`;
}
let heatRows = null;
function heat(rows) {
  heatRows = rows;
  const box = $('#heatbox');
  if (!rows || !rows.length) { box.hidden = true; return; }
  box.hidden = false;
  const freqs = rows[0].f.map((c) => c.freq);
  let h = '<thead><tr><th>UT</th>' + freqs.map((f) => `<th>${f.toFixed(1)}</th>`).join('') + '<th>MUF</th></tr></thead><tbody>';
  for (const r of rows) {
    h += `<tr><td class="h">${String(r.hour).padStart(2, '0')}</td>`;
    for (const c of r.f) {
      const tip = `${c.freq.toFixed(2)} MHz at ${r.hour} UT: REL ${(100 * c.rel).toFixed(0)}%, SNR ${c.snr.toFixed(0)} dB-Hz, ${c.dbu.toFixed(0)} dBµV/m, mode ${c.mode.trim() || '—'}`;
      h += `<td style="background:${relColor(c.rel)}" title="${tip}">${Math.round(100 * c.rel)}</td>`;
    }
    h += `<td class="h">${r.muf > 0 ? r.muf.toFixed(1) : '—'}</td></tr>`;
  }
  $('#heat').innerHTML = h + '</tbody>';
}

// ------------------------------------------------------------ area map
const SCALES = {
  REL: { lo: 0, hi: 1, unit: '', fmt: (v) => (100 * v).toFixed(0) + '%' },
  SNR: { lo: 0, hi: 90, unit: ' dB-Hz', fmt: (v) => v.toFixed(0) },
  SNRxx: { lo: 0, hi: 90, unit: ' dB-Hz', fmt: (v) => v.toFixed(0) },
  DBU: { lo: -30, hi: 60, unit: ' dBµV/m', fmt: (v) => v.toFixed(0) },
  SDBW: { lo: -170, hi: -80, unit: ' dBW', fmt: (v) => v.toFixed(0) },
  MUF: { lo: 0, hi: 40, unit: ' MHz', fmt: (v) => v.toFixed(1) },
};
// perceptual-ish ramp (dark blue → teal → yellow)
const STOPS = [[0, [37, 52, 148]], [0.25, [44, 127, 184]], [0.5, [65, 182, 196]], [0.75, [161, 218, 180]], [1, [255, 255, 204]]];
function ramp(t) {
  t = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    if (t <= STOPS[i][0]) {
      const [a, ca] = STOPS[i - 1], [b, cb] = STOPS[i];
      const u = (t - a) / (b - a);
      return ca.map((x, k) => Math.round(x + (cb[k] - x) * u));
    }
  }
  return STOPS[STOPS.length - 1][1];
}

let land = null, grid = null, lastVoa = '', lastVg = '', areaP = null;
fetch('land.json').then((r) => r.json()).then((j) => { land = j.rings; drawMap(); }).catch(() => {});

const RE = 6370, D2R = Math.PI / 180;
function aeProject(lat0, lon0, lat, lon) {
  const p0 = lat0 * D2R, p = lat * D2R, dl = (lon - lon0) * D2R;
  const cosc = Math.max(-1, Math.min(1, Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * Math.cos(dl)));
  const c = Math.acos(cosc);
  const az = Math.atan2(Math.sin(dl) * Math.cos(p), Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * Math.cos(dl));
  return { x: RE * c * Math.sin(az), y: RE * c * Math.cos(az), c };
}

$('#f-area').addEventListener('submit', async (e) => {
  e.preventDefault();
  const f = e.target;
  if (!(await applyLocators(f))) return status('#s-area', 'Check the station location.', true);
  const anim = f.elements.anim.checked;
  const p = { ...common(f), hour: Math.round(num(f, 'hour')), freq: num(f, 'freq'),
    range: parseFloat(f.elements.range.value), grid: parseInt(f.elements.grid.value, 10), method: 30 };
  if (anim) p.hours = Array.from({ length: 24 }, (_, i) => i + 1);
  const errs = validate(p);
  if (errs.length) return status('#s-area', errs.join('; '), true);
  const btn = $('button[type=submit]', f), stop = $('#cancel-area');
  btn.disabled = true;
  stop.hidden = false;
  stopPlay();
  status('#s-area', `Running ${p.grid * p.grid} grid points${anim ? ' × 24 hours' : ''}…`);
  // the previous run stays on show (and playable) until this one's first plot arrives
  const voa = areaVoa(p), fr = [];
  const t0 = performance.now();
  const r = await call({ kind: 'area', voa, name: 'webarea.voa' }, ([n, name, text]) => {
    if (!text) return;
    fr[n - 1] = { name, text, grid: parseVg(text), hour: anim ? p.hours[n - 1] : p.hour, p };
    if (frames !== fr) {
      stopPlay();
      frames = fr;
      lastVoa = voa;
      $('#anim').hidden = !anim;
      $('#dl-vg').disabled = false;
      $('#dl-voa').disabled = false;
    }
    if (anim) {
      status('#s-area', `Hour ${n} of 24 done (${((performance.now() - t0) / 1000).toFixed(0)} s)…`);
      showFrame(n - 1);
    }
  });
  btn.disabled = false;
  stop.hidden = true;
  if (r.cancelled) {
    if (frames !== fr) return status('#s-area', 'Cancelled.');
    return status('#s-area', anim ? `Cancelled after ${fr.length} of 24 hours. Press ▶ or drag the slider.` : 'Cancelled.');
  }
  if (r.error) return status('#s-area', 'VOACAP stopped: ' + r.error, true);
  if (r.stopped || !fr.length) return status('#s-area', 'VOACAP stopped: ' + (r.stopped || 'no output'), true);
  showFrame(0);
  status('#s-area', `${grid.cells.length} points${anim ? ' × ' + fr.length + ' hours' : ''} in ${(r.ms / 1000).toFixed(1)} s. `
    + (anim ? 'Press ▶ or drag the slider.' : grid.label.trim()));
});
$('#cancel-area').addEventListener('click', cancelRuns);

// ------------------------------------------------------------ 24-hour animation
let frames = [], cur = 0, timer = null;
$('#f-area').elements.anim.addEventListener('change', (e) => { $('#f-area').elements.hour.disabled = e.target.checked; });
function showFrame(k) {
  if (!frames[k]) return;
  cur = k;
  grid = frames[k].grid;
  areaP = frames[k].p;        // the grid on show and its centre/range change together
  lastVg = frames[k].text;
  const sl = $('#hour');
  sl.max = String(Math.max(1, frames.filter(Boolean).length));
  sl.value = String(k + 1);
  $('#hourlbl').textContent = `${String(frames[k].hour).padStart(2, '0')} UT`;
  drawMap();
}
function stopPlay() { if (timer) { clearInterval(timer); timer = null; } $('#play').textContent = '▶'; $('#play').setAttribute('aria-label', 'Play'); }
$('#play').addEventListener('click', () => {
  if (timer) return stopPlay();
  if (frames.length < 2) return;
  $('#play').textContent = '⏸';
  $('#play').setAttribute('aria-label', 'Pause');
  timer = setInterval(() => showFrame((cur + 1) % frames.filter(Boolean).length), 700);
});
$('#hour').addEventListener('input', (e) => { stopPlay(); showFrame(parseInt(e.target.value, 10) - 1); });
$('#param').addEventListener('change', drawMap);
$('#dl-vg').addEventListener('click', () => lastVg && download(frames[cur] ? frames[cur].name : 'webarea.vg1', lastVg));
$('#dl-voa').addEventListener('click', () => lastVoa && download('webarea.voa', lastVoa));

function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }

function drawMap() {
  const cv = $('#map');
  if (!cv.offsetParent && !$('#area').classList.contains('on')) return;
  const ctx = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  ctx.fillStyle = css('--ocean');
  ctx.fillRect(0, 0, W, H);
  const f = $('#f-area');
  const lat0 = areaP ? areaP.tlat : num(f, 'tlat'), lon0 = areaP ? areaP.tlon : num(f, 'tlon');
  const R = areaP ? areaP.range : parseFloat(f.elements.range.value);
  const sx = (x) => W / 2 + (x / R) * (W / 2), sy = (y) => H / 2 - (y / R) * (H / 2);
  const key = $('#param').value, sc = SCALES[key];
  // grid cells: the VOACAP great-circle grid is regular in this projection
  if (grid && areaP) {
    const n = grid.nx, step = (2 * R) / (n - 1);
    for (const c of grid.cells) {
      const v = c.v[key];
      if (!Number.isFinite(v)) continue;
      const x = -R + (c.ix - 1) * step, y = -R + (c.iy - 1) * step;
      // grid corners past the antipode: GRIDXY wraps them to somewhere else
      // on the globe, so they have no place on this map
      if (Math.hypot(x, y) > Math.PI * RE) continue;
      const [r, g, b] = ramp((v - sc.lo) / (sc.hi - sc.lo));
      ctx.fillStyle = `rgb(${r},${g},${b})`;
      ctx.fillRect(Math.floor(sx(x - step / 2)), Math.floor(sy(y + step / 2)),
        Math.ceil((step / R) * (W / 2)) + 1, Math.ceil((step / R) * (H / 2)) + 1);
    }
  }
  // land outline
  if (land && Number.isFinite(lat0) && Number.isFinite(lon0)) {
    ctx.strokeStyle = css('--coast');
    ctx.lineWidth = 1;
    ctx.fillStyle = grid ? 'transparent' : css('--land');
    for (const ring of land) {
      ctx.beginPath();
      let pen = false, px = 0, py = 0;
      for (const [lon, lat] of ring) {
        const q = aeProject(lat0, lon0, lat, lon);
        const X = sx(q.x), Y = sy(q.y);
        const jump = pen && Math.hypot(X - px, Y - py) > W / 6;
        if (q.c > Math.PI * 0.985 || jump) { pen = false; if (q.c > Math.PI * 0.985) continue; }
        if (!pen) { ctx.moveTo(X, Y); pen = true; } else ctx.lineTo(X, Y);
        px = X; py = Y;
      }
      if (!grid) ctx.fill();
      ctx.stroke();
    }
  }
  // range rings every 5000 km and the transmitter
  ctx.strokeStyle = css('--muted');
  ctx.globalAlpha = 0.35;
  ctx.setLineDash([3, 4]);
  for (let d = 5000; d <= R * 1.42; d += 5000) {
    ctx.beginPath();
    ctx.arc(W / 2, H / 2, (d / R) * (W / 2), 0, 2 * Math.PI);
    ctx.stroke();
  }
  ctx.setLineDash([]);
  ctx.globalAlpha = 1;
  ctx.fillStyle = css('--warn');
  ctx.beginPath();
  ctx.arc(W / 2, H / 2, 4.5, 0, 2 * Math.PI);
  ctx.fill();
  legend(key, sc);
}

function legend(key, sc) {
  const el = $('#legend');
  el.innerHTML = '';
  const c = document.createElement('canvas');
  c.width = 220; c.height = 12;
  const x = c.getContext('2d');
  for (let i = 0; i < 220; i++) { const [r, g, b] = ramp(i / 219); x.fillStyle = `rgb(${r},${g},${b})`; x.fillRect(i, 0, 1, 12); }
  const lo = document.createElement('span'), hi = document.createElement('span');
  lo.textContent = sc.fmt(sc.lo); hi.textContent = sc.fmt(sc.hi) + sc.unit;
  el.append(lo, c, hi);
}

// hover / tap readout
function readout(ev) {
  if (!grid || !areaP) return;
  const cv = $('#map'), b = cv.getBoundingClientRect();
  const R = areaP.range, n = grid.nx, step = (2 * R) / (n - 1);
  const X = ((ev.clientX - b.left) / b.width * 2 - 1) * R;
  const Y = (1 - (ev.clientY - b.top) / b.height * 2) * R;
  const ix = Math.round((X + R) / step) + 1, iy = Math.round((Y + R) / step) + 1;
  const c = grid.cells.find((q) => q.ix === ix && q.iy === iy);
  const off = c && Math.hypot(-R + (ix - 1) * step, -R + (iy - 1) * step) > Math.PI * RE;   // not drawn (see drawMap)
  if (!c || off) { $('#readout').textContent = ''; return; }
  const v = c.v;
  const lon = c.lon > 180 ? c.lon - 360 : c.lon;
  $('#readout').textContent = `${c.lat.toFixed(1)}°, ${lon.toFixed(1)}°: REL ${(100 * v.REL).toFixed(0)}%, `
    + `SNR ${v.SNR.toFixed(0)} dB-Hz, ${v.DBU.toFixed(0)} dBµV/m, MUF ${v.MUF.toFixed(1)} MHz, mode ${v.MODE || '—'}`;
}
$('#map').addEventListener('pointermove', readout);
$('#map').addEventListener('pointerdown', readout);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { drawMap(); if (heatRows) heat(heatRows); });

// ------------------------------------------------------------ antennas
(function init() {
  call({ kind: 'init' }).then((r) => {
    if (r.cancelled) { init(); return; }
    if (r.error) { status('#s-p2p', 'Could not load data: ' + r.error, true); return; }
    const opts = r.antennas.map(([k, t]) => `<option value="${k}">${k}${t ? ' — ' + t.replace(/</g, '&lt;').slice(0, 48) : ''}</option>`).join('');
    for (const s of $$('select[data-ant]')) { s.innerHTML = opts; s.value = s.dataset.ant; }
    drawMap();
  });
})();

// restore the last tab (after everything above is initialised)
try { const t = localStorage.getItem('voa-tab'); if (t && $('#' + t)) $('#' + t).click(); } catch { /* ignore */ }

// ------------------------------------------------------------ links that pre-fill the forms
// ?tloc=CM87xi&rloc=JA1&month=11&year=2026&ssn=120&mode=cw&bands=40,20,15&tab=area&theme=dark
// (Contest_Plan's VOACAP tab opens the page this way)
(function prefill() {
  const q = new URLSearchParams(location.search);
  if (![...q.keys()].length) return;
  const th = q.get('theme');
  if (th === 'dark' || th === 'light') { document.documentElement.dataset.theme = th; drawMap(); }
  for (const f of [$('#f-p2p'), $('#f-area')]) {
    for (const k of ['month', 'year', 'ssn']) if (q.has(k) && f.elements[k]) f.elements[k].value = q.get(k);
    for (const k of ['tloc', 'rloc']) {
      if (q.has(k) && f.elements[k]) { f.elements[k].value = q.get(k); applyLocator(f.elements[k]); }
    }
    const m = q.get('mode');
    if (m) { const b = $(`[data-mode="${m.toLowerCase()}"]`, f); if (b) b.click(); }
    if (q.has('bands')) {
      const want = q.get('bands').split(',').map((x) => x.trim());
      const chips = $$('[data-band]', f).filter((b) => want.includes(b.dataset.band));
      for (const b of $('[data-bands]', f).dataset.bands === 'multi' ? chips : chips.slice(0, 1)) b.click();
    }
  }
  if (q.get('tab') === 'area') $('#t-area').click();
  if (q.get('tab') === 'p2p') $('#t-p2p').click();
})();
