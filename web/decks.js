// Build VOACAP input from form values, and parse what the engine writes.
// Pure functions (no DOM) so tests/web_decks.mjs can check them in node.
import { fmt } from '../engine/fortran.js';

const F = (x, w, d) => fmt(`(f${w}.${d})`, x)[0];
const card = (name, rest) => name.padEnd(10) + rest;
const clean20 = (s) => String(s || '').replace(/[^\x20-\x7e]/g, '').slice(0, 20).padEnd(20);

export const NOISE = [
  { v: 140, label: 'Industrial (140)' },
  { v: 145, label: 'Residential (145)' },
  { v: 150, label: 'Rural (150)' },
  { v: 164, label: 'Remote (164)' },
];

// The METHODs worth offering in a form (all 30 run; these are the useful ones)
export const METHODS = [
  { v: 30, label: '30 — short/long path smoothed (default)' },
  { v: 20, label: '20 — complete system performance' },
  { v: 21, label: '21 — forced long path' },
  { v: 22, label: '22 — forced short path' },
  { v: 25, label: '25 — all modes table' },
  { v: 26, label: '26 — MUF/FOT/LUF table' },
  { v: 28, label: '28 — MUF/FOT/LUF graph' },
  { v: 13, label: '13 — transmit antenna pattern' },
  { v: 1, label: '1 — ionospheric parameters' },
  { v: 2, label: '2 — ionograms' },
];

// Ham bands VOACAP covers (2-30 MHz), with a frequency in each mode's segment
export const BANDS = [
  { band: '80', cw: 3.530, ssb: 3.750, ft8: 3.573 },
  { band: '60', cw: 5.3585, ssb: 5.3305, ft8: 5.357 },
  { band: '40', cw: 7.030, ssb: 7.150, ft8: 7.074 },
  { band: '30', cw: 10.115, ssb: null, ft8: 10.136 },
  { band: '20', cw: 14.030, ssb: 14.250, ft8: 14.074 },
  { band: '17', cw: 18.080, ssb: 18.140, ft8: 18.100 },
  { band: '15', cw: 21.030, ssb: 21.300, ft8: 21.074 },
  { band: '12', cw: 24.900, ssb: 24.950, ft8: 24.915 },
  { band: '10', cw: 28.030, ssb: 28.400, ft8: 28.074 },
];
// Required SNR (VOACAP's REQ. SNR, dB in 1 Hz) per mode, and where it comes from
export const MODES = [
  { id: 'cw', label: 'CW', snr: 38, basis: '38 dB-Hz: what VOACAP needed to predict RBN skimmer spots of the NCDXF beacons (Sept 2026, validate/)' },
  { id: 'ssb', label: 'SSB', snr: 48, basis: '48 dB-Hz = 14 dB in 2.4 kHz, a usable voice channel' },
  { id: 'ft8', label: 'FT8', snr: 13, basis: "13 dB-Hz = −21 dB in 2.5 kHz, WSJT-X's decode limit" },
];
/** frequencies for the chosen bands in a mode's segment (bands with no segment are skipped) */
export function bandFreqs(bands, mode) {
  return BANDS.filter((b) => bands.includes(b.band) && b[mode] !== null).map((b) => b[mode]);
}

export function validate(p) {
  const errs = [];
  const rng = (v, lo, hi, what) => { if (!(Number.isFinite(v) && v >= lo && v <= hi)) errs.push(`${what} must be ${lo} … ${hi}`); };
  rng(p.tlat, -90, 90, 'TX latitude');
  rng(p.tlon, -180, 180, 'TX longitude');
  if (p.rlat !== undefined) { rng(p.rlat, -90, 90, 'RX latitude'); rng(p.rlon, -180, 180, 'RX longitude'); }
  rng(p.month, 1, 12, 'Month');
  if (p.year !== undefined) rng(p.year, 1900, 2100, 'Year');
  rng(p.ssn, 0, 300, 'SSN');
  rng(p.power, 0.0001, 9999, 'TX power (kW)');
  // an empty field is NaN: the deck then prints "NaN" and VOACAP stops after
  // echoing the input, with no prediction and no error
  rng(p.noise, 100, 200, 'Man-made noise (−dBW)');
  rng(p.minAngle, 0, 80, 'Min angle (°)');
  rng(p.reqRel, 0, 100, 'Req. REL (%)');
  rng(p.reqSnr, -50, 150, 'Req. SNR (dB-Hz)');
  if (p.hours) { for (const h of p.hours) rng(h, 1, 24, 'Hour UT'); }
  else if (p.hour !== undefined) rng(p.hour, 1, 24, 'Hour UT');
  if (p.freqs) {
    if (!p.freqs.length || p.freqs.length > 11) errs.push('give 1 … 11 frequencies');
    for (const f of p.freqs) rng(f, 2, 30, 'Frequency (MHz)');
  }
  if (p.freq !== undefined) rng(p.freq, 2, 30, 'Frequency (MHz)');
  return errs;
}

/** Point-to-point deck (the voacapx.dat VOACAP reads). */
export function p2pDeck(p) {
  const L = [];
  const NS = (v) => (v >= 0 ? 'N' : 'S'), EW = (v) => (v >= 0 ? 'E' : 'W');
  L.push('LINEMAX      55       number of lines-per-page');
  L.push(card('COEFFS', p.coeffs || 'CCIR'));
  L.push('TIME          1   24    1    1');
  L.push(card('MONTH', String(p.year || 2026).padStart(5) + F(p.month, 5, 2)));
  L.push(card('SUNSPOT', F(p.ssn, 5, 0)));
  L.push(card('LABEL', clean20(p.tname) + clean20(p.rname)));
  L.push(card('CIRCUIT', F(Math.abs(p.tlat), 5, 2) + NS(p.tlat) + F(Math.abs(p.tlon), 9, 2) + EW(p.tlon)
    + F(Math.abs(p.rlat), 9, 2) + NS(p.rlat) + F(Math.abs(p.rlon), 9, 2) + EW(p.rlon)
    + '  ' + (p.longPath ? 'L' : 'S') + ' ' + String(p.longPath ? 1 : 0).padStart(5)));
  L.push(card('SYSTEM', F(1.0, 5, 0) + F(p.noise, 5, 0) + F(p.minAngle, 5, 2) + F(p.reqRel, 5, 0)
    + F(p.reqSnr, 5, 1) + F(3.0, 5, 2) + F(0.1, 5, 2)));
  L.push(card('FPROB', ' 1.00 1.00 1.00 0.00'));
  L.push(card('ANTENNA', '    1    1    2   30' + F(p.tdesign || 0, 10, 3) + '[' + p.tant.padEnd(21).slice(0, 21) + ']'
    + F(p.tbeam || 0, 5, 1) + F(p.power, 10, 4)));
  L.push(card('ANTENNA', '    2    2    2   30' + F(0, 10, 3) + '[' + p.rant.padEnd(21).slice(0, 21) + ']'
    + F(p.rbeam || 0, 5, 1) + F(0, 10, 4)));
  const fr = p.freqs.slice(0, 11);
  while (fr.length < 11) fr.push(0);
  L.push(card('FREQUENCY', fr.map((f) => F(f, 5, 2)).join('')));
  L.push(card('METHOD', String(p.method).padStart(5) + '    0'));
  L.push('EXECUTE');
  L.push('QUIT');
  return L.join('\n') + '\n';
}

const latStr = (v) => Math.abs(v).toFixed(2) + (v >= 0 ? 'N' : 'S');
const lonStr = (v) => Math.abs(v).toFixed(2) + (v >= 0 ? 'E' : 'W');

/** Area-coverage input file (.voa), as the VOACAP area GUI writes it. */
export function areaVoa(p) {
  // one plot per hour in p.hours (up to 25), else the single p.hour
  const hours = p.hours || [p.hour];
  const each = (v) => hours.map(() => v);
  const pad9 = (a) => { const r = a.slice(); while (r.length < 9) r.push(0); return r; };
  const R = p.range;
  const L = [];
  L.push('Model    :VOACAP');
  L.push('Colors   :Black    :Blue     :Ignore   :Ignore   :Red      :Black with shading');
  L.push('Cities   :Receive.cty');
  L.push('Nparms   :    1');
  L.push('Parameter:REL      0');
  L.push('Transmit :' + latStr(p.tlat).padEnd(10) + lonStr(p.tlon).padEnd(10) + clean20(p.tname) + ' ' + (p.longPath ? 'Long ' : 'Short'));
  L.push('Pcenter  :' + latStr(p.tlat).padEnd(10) + lonStr(p.tlon).padEnd(10) + clean20(p.tname));
  L.push('Area     :' + [-R, R, -R, R].map((v) => F(v, 10, 1)).join(''));
  L.push('Gridsize :' + String(p.grid).padStart(5) + '    0');
  L.push('Method   :' + String(p.method || 30).padStart(5));
  L.push('Coeffs   :' + (p.coeffs || 'CCIR'));
  L.push('Months   :' + pad9(each(p.month)).map((m) => F(m, 7, 2)).join(''));
  L.push('Ssns     :' + pad9(each(Math.round(p.ssn))).map((v) => String(v).padStart(7)).join(''));
  L.push('Hours    :' + pad9(hours).map((v) => String(v).padStart(7)).join(''));
  L.push('Freqs    :' + pad9(each(p.freq)).map((v) => F(v, 7, 3)).join(''));
  L.push('System   :' + String(p.noise).padStart(5) + F(p.minAngle, 10, 3) + String(Math.round(p.reqRel)).padStart(5)
    + String(Math.round(p.reqSnr)).padStart(5) + F(3, 10, 3) + F(0.1, 10, 3));
  L.push('Fprob    : 1.00 1.00 1.00 0.00');
  L.push('Rec Ants :[' + p.rant.padEnd(21).slice(0, 21) + ']  gain=' + F(0, 6, 1) + F(0, 6, 1));
  L.push('Tx Ants  :[' + p.tant.padEnd(21).slice(0, 21) + ']' + F(p.tdesign || 0, 7, 3) + F(p.tbeam || 0, 6, 1) + ' ' + F(p.power, 10, 4));
  return L.join('\r\n') + '\r\n';
}

export const AREA_FIELDS = ['MUF', 'MODE', 'ANGLE', 'DELAY', 'VHITE', 'MUFda', 'LOSS', 'DBU', 'SDBW', 'NDBW',
  'SNR', 'RPWRG', 'REL', 'MPROB', 'SPROB', 'TGAIN', 'RGAIN', 'SNRxx', 'DU', 'DL', 'SIGLW', 'SIGUP', 'PWRCT', 'ANGLER'];

/** Parse a .vgN grid file (one frequency) -> { label, nx, ny, cells[{ix,iy,lat,lon,v:{...}}] }. */
export function parseVg(text) {
  const lines = text.replace(/\r/g, '').split('\n');
  const label = lines[1] || '';
  const nx = -parseInt(lines[2].slice(0, 3), 10) || Math.abs(parseInt(lines[2].slice(0, 3), 10));
  const ny = Math.abs(parseInt(lines[2].slice(3, 6), 10));
  const cells = [];
  for (const ln of lines.slice(3)) {
    if (ln.length < 26) continue;
    const v = {};
    AREA_FIELDS.forEach((k, i) => {
      const s = ln.slice(26 + 6 * i, 32 + 6 * i);
      v[k] = k === 'MODE' ? s.trim() : parseFloat(s);
    });
    cells.push({ ix: parseInt(ln.slice(0, 3), 10), iy: parseInt(ln.slice(3, 6), 10),
      lat: parseFloat(ln.slice(6, 16)), lon: parseFloat(ln.slice(16, 26)), v });
  }
  return { label, nx: Math.abs(nx), ny, cells };
}

/** Observer for runDeck({onHour}): collect per-hour, per-frequency results. */
export function hourCollector() {
  const rows = [];
  const onHour = (S, JT) => {
    if (S.METSET.ITRUN !== 7) return;
    const nf = S.TON.NF, SO = S.SON, IT = S.TIME.IT;
    const f = [];
    for (let k = 1; k <= nf; k++) {
      f.push({ freq: S.FRQ.FREL[k], rel: SO.RELIAB[k], snr: SO.SNDB[k], dbu: SO.DBU[k], sdbw: SO.DBW[k],
        mode: S.ALPHA.MODE[k], angle: SO.ANGLE[k] });
    }
    rows.push({ hour: JT, muf: S.MUFS.ALLMUF[IT], fot: S.MUFS.FOT[IT], luf: S.MUFS.XLUF[IT], f });
  };
  return { rows, onHour };
}
