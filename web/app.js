import { p2pDeck, areaVoa, parseVg, validate, NOISE, METHODS } from './decks.js';

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

// ------------------------------------------------------------ worker RPC
const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' });
let seq = 0;
const pending = new Map();
worker.onmessage = (e) => { const p = pending.get(e.data.id); if (p) { pending.delete(e.data.id); p(e.data); } };
const call = (msg) => new Promise((res) => { const id = ++seq; pending.set(id, res); worker.postMessage({ ...msg, id }); });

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
  const dark = matchMedia('(prefers-color-scheme: dark)').matches && document.documentElement.dataset.theme !== 'light';
  return `hsl(${h} ${dark ? 45 : 60}% ${dark ? 30 + 8 * t : 88 - 22 * t}%)`;
}
function heat(rows) {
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
  const p = { ...common(f), hour: Math.round(num(f, 'hour')), freq: num(f, 'freq'),
    range: parseFloat(f.elements.range.value), grid: parseInt(f.elements.grid.value, 10), method: 30 };
  const errs = validate(p);
  if (!(p.hour >= 1 && p.hour <= 24)) errs.push('Hour must be 1 … 24');
  if (errs.length) return status('#s-area', errs.join('; '), true);
  const btn = $('button[type=submit]', f);
  btn.disabled = true;
  status('#s-area', `Running ${p.grid * p.grid} grid points…`);
  lastVoa = areaVoa(p);
  const r = await call({ kind: 'area', voa: lastVoa, name: 'webarea.voa' });
  btn.disabled = false;
  if (r.error) return status('#s-area', 'VOACAP stopped: ' + r.error, true);
  if (r.stopped || !r.vg[0] || !r.vg[0][1]) return status('#s-area', 'VOACAP stopped: ' + (r.stopped || 'no output'), true);
  lastVg = r.vg[0][1];
  $('#dl-vg').disabled = false;
  $('#dl-voa').disabled = false;
  grid = parseVg(lastVg);
  areaP = p;
  status('#s-area', `${grid.cells.length} points in ${(r.ms / 1000).toFixed(1)} s. ${grid.label.trim()}`);
  drawMap();
});
$('#param').addEventListener('change', drawMap);
$('#dl-vg').addEventListener('click', () => lastVg && download('webarea.vg1', lastVg));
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
  if (!c) { $('#readout').textContent = ''; return; }
  const v = c.v;
  const lon = c.lon > 180 ? c.lon - 360 : c.lon;
  $('#readout').textContent = `${c.lat.toFixed(1)}°, ${lon.toFixed(1)}°: REL ${(100 * v.REL).toFixed(0)}%, `
    + `SNR ${v.SNR.toFixed(0)} dB-Hz, ${v.DBU.toFixed(0)} dBµV/m, MUF ${v.MUF.toFixed(1)} MHz, mode ${v.MODE || '—'}`;
}
$('#map').addEventListener('pointermove', readout);
$('#map').addEventListener('pointerdown', readout);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', drawMap);

// ------------------------------------------------------------ antennas
call({ kind: 'init' }).then((r) => {
  if (r.error) { status('#s-p2p', 'Could not load data: ' + r.error, true); return; }
  const opts = r.antennas.map(([k, t]) => `<option value="${k}">${k}${t ? ' — ' + t.replace(/</g, '&lt;').slice(0, 48) : ''}</option>`).join('');
  for (const s of $$('select[data-ant]')) { s.innerHTML = opts; s.value = s.dataset.ant; }
  drawMap();
});

// restore the last tab (after everything above is initialised)
try { const t = localStorage.getItem('voa-tab'); if (t && $('#' + t)) $('#' + t).click(); } catch { /* ignore */ }
