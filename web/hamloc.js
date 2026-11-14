// Station location from a Maidenhead grid, "lat, lon" or a callsign.
// A line-for-line port of hamcore/locate.py (locate_call, maiden_to_latlon,
// parse_qth) over hamcore's own dxcc.json / itu.json (web/ham/, copied by
// tools/sync_hamcore.py).  tests/hamloc.test.mjs checks it against hamcore.
let DXCC = null, ITU = null, ENTITY_REC = null;

/** dxcc = hamcore data/dxcc.json, itu = data/itu.json */
export function setHamData(dxcc, itu) {
  DXCC = {};
  for (const rec of dxcc.entities || []) {
    for (const pf of rec.prefixes || []) if (!(pf.toUpperCase() in DXCC)) DXCC[pf.toUpperCase()] = rec;
  }
  for (const [k, v] of Object.entries(dxcc.lookup || {})) if (!(k.toUpperCase() in DXCC)) DXCC[k.toUpperCase()] = v;
  ITU = itu.lookup || {};
  ENTITY_REC = {};
  for (const e of dxcc.entities || []) ENTITY_REC[e.entity] = e;
}
export const hasHamData = () => DXCC !== null;

const SUFFIXES = new Set(['P', 'M', 'MM', 'AM', 'QRP', 'A', 'B']);
const isAlpha = (c) => /[A-Za-z]/.test(c);

function callCores(call) {
  call = (call || '').toUpperCase().trim();
  if (!call.includes('/')) return call ? [call] : [];
  const parts = call.split('/').filter((p) => p && !SUFFIXES.has(p) && [...p].some(isAlpha));
  const s = parts.sort((a, b) => a.length - b.length);      // stable, like sorted(key=len)
  return s.length ? s : [call.replace(/\//g, '')];
}

function leadingAlpha(head) {
  let i = 0;
  while (i < head.length && isAlpha(head[i])) i++;
  return i;
}

function lookupHead(core) {
  if (core in DXCC) return [DXCC[core], core, core];
  const m = /^([A-Z0-9]+?\d)/.exec(core);
  const head = m ? m[1] : core;
  for (let n = head.length; n > 0; n--) {
    const key = head.slice(0, n);
    if (key in DXCC) return [DXCC[key], key, head];
  }
  return [null, null, null];
}

const PREFIX_OVERRIDES = [
  [/^KP[34]/, 'Puerto Rico'],
  [/^KP2/, 'Virgin Is.'],
  [/^[AKNW]H6/, 'Hawaii'],
  [/^[AKNW]H7(?!K)/, 'Hawaii'],
  [/^[AKNW]H2/, 'Guam'],
  [/^[AKNW]H0/, 'Mariana Is.'],
  [/^[AKNW]L\d/, 'Alaska'],
  [/^E[A-H]8/, 'Canary Is.'],
  [/^E[A-H]9/, 'Ceuta & Melilla'],
  [/^(?:R[A-Z]?|U[A-I])[890]/, 'Asiatic Russia'],
  [/^(?:R[A-Z]?|U[A-I])2F/, 'Kaliningrad'],
  [/^R1(?!F)/, 'European Russia'],
  [/^(?:R[A-Z]?|U[A-I])[2-7]/, 'European Russia'],
];

function overrideEntity(call) {
  for (const core of callCores(call)) for (const [rx, ent] of PREFIX_OVERRIDES) if (rx.test(core)) return ent;
  return '';
}

function dxccMatch(call) {
  const ent = overrideEntity(call);
  if (ent) return [ENTITY_REC[ent] || { entity: ent }, true];
  for (const core of callCores(call)) {
    const [rec, key, head] = lookupHead(core);
    if (rec) return [rec, key.length >= leadingAlpha(head)];
  }
  return [null, false];
}

function resolveItu(call) {
  for (const core of callCores(call)) {
    const rec = ITU[core.slice(0, 2)];
    if (rec && rec.cont) return rec;
  }
  return null;
}

function callCore(call) {
  for (const c of callCores(call)) if (lookupHead(c)[0]) return c;
  const cores = callCores(call);
  return cores.length ? cores[0] : (call || '').toUpperCase().trim();
}

const US_AREAS = {
  0: [41.5, -96.0], 1: [43.5, -71.5], 2: [42.0, -75.0], 3: [40.0, -77.0], 4: [33.0, -82.0],
  5: [32.0, -97.0], 6: [37.0, -120.0], 7: [44.0, -114.0], 8: [40.5, -82.5], 9: [42.0, -89.0],
};
const CA_AREAS = {
  VE1: [45.0, -63.0], VE2: [49.0, -72.0], VE3: [45.5, -80.0], VE4: [53.0, -98.0], VE5: [53.0, -106.0],
  VE6: [54.0, -115.0], VE7: [53.0, -123.0], VE8: [64.0, -120.0], VE9: [46.5, -66.0],
  VO1: [47.6, -53.0], VO2: [53.5, -60.0], VY1: [63.0, -135.0], VY2: [46.3, -63.1], VY0: [64.0, -95.0],
};

function refineDomestic(call, entity, lat, lon) {
  const core = callCore(call);
  if (entity === 'United States of America') {
    const m = /\d/.exec(core);
    if (m && m[0] in US_AREAS) return [...US_AREAS[m[0]], true];
    return [lat, lon, true];
  }
  if (entity === 'Canada') {
    const m = /^(VE|VA|VO|VY)(\d)/.exec(core);
    if (m) {
      const key = (m[1] === 'VE' || m[1] === 'VA' ? 'VE' : m[1]) + m[2];
      if (key in CA_AREAS) return [...CA_AREAS[key], true];
    }
    return [lat, lon, true];
  }
  return [lat, lon, false];
}

/** hamcore locate_call: {entity, lat, lon, cont, src: 'dxcc'|'itu'|'none'} */
export function locateCall(call) {
  const [rec, confident] = dxccMatch(call);
  const fromDxcc = (r) => {
    const [lat, lon] = refineDomestic(call, r.entity, r.lat ?? null, r.lon ?? null);
    return { entity: r.entity ?? null, lat, lon, cont: (r.cont || '').split('/')[0] || null, src: 'dxcc' };
  };
  if (rec && confident) return fromDxcc(rec);
  const irec = resolveItu(call);
  if (irec) {
    const [lat, lon] = refineDomestic(call, irec.country, irec.lat ?? null, irec.lon ?? null);
    return { entity: irec.country ?? null, lat, lon, cont: irec.cont ?? null, src: 'itu' };
  }
  if (rec) return fromDxcc(rec);
  return { entity: null, lat: null, lon: null, cont: null, src: 'none' };
}

/** hamcore maiden_to_latlon: centre of a 4- or 6-character grid */
export function maidenToLatLon(grid) {
  const g = (grid || '').trim().toUpperCase();
  if (g.length < 4) return null;
  const c = (i) => g.charCodeAt(i);
  let lon = (c(0) - 65) * 20 - 180, lat = (c(1) - 65) * 10 - 90;
  lon += (c(2) - 48) * 2;
  lat += (c(3) - 48) * 1;
  if (g.length >= 6 && isAlpha(g[4]) && isAlpha(g[5])) {
    lon += (c(4) - 65) * (2.0 / 24.0) + (1.0 / 24.0);
    lat += (c(5) - 65) * (1.0 / 24.0) + (0.5 / 24.0);
  } else {
    lon += 1.0;
    lat += 0.5;
  }
  return [lat, lon];
}

const LATLON = /^\s*(-?\d+(?:\.\d+)?)[,\s]+(-?\d+(?:\.\d+)?)\s*$/;
const GRID = /^[A-Ra-r]{2}\d{2}([A-Xa-x]{2})?$/;
// 8-character (extended square) grids: not in hamcore's parse_qth, but without
// this they look like callsigns and "CM87xi12" lands in Cuba (prefix CM)
const GRID8 = /^[A-Ra-r]{2}\d{2}[A-Xa-x]{2}\d{2}$/;

/**
 * What a ham types for a station: "CM87", "CM87xi", "37.3, -121.9" or a
 * callsign.  Returns {lat, lon, what} or {error}.
 */
export function parseStation(text) {
  const s = (text || '').trim();
  if (!s) return { error: 'empty' };
  let m = LATLON.exec(s);
  if (m) {
    const lat = parseFloat(m[1]), lon = parseFloat(m[2]);
    if (!(lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180)) return { error: 'latitude/longitude out of range' };
    return { lat, lon, what: 'position' };
  }
  if (GRID.test(s)) {
    const [lat, lon] = maidenToLatLon(s);
    return { lat, lon, what: `grid ${s.slice(0, 2).toUpperCase()}${s.slice(2, 4)}${s.slice(4).toLowerCase()} (centre)` };
  }
  if (GRID8.test(s)) {
    const [lat6, lon6] = maidenToLatLon(s.slice(0, 6));          // centre of the 6-character square
    const lon = lon6 - 1 / 24 + (s.charCodeAt(6) - 48) * (2 / 240) + 1 / 240;
    const lat = lat6 - 0.5 / 24 + (s.charCodeAt(7) - 48) * (1 / 240) + 0.5 / 240;
    return { lat, lon, what: `grid ${s.slice(0, 2).toUpperCase()}${s.slice(2, 4)}${s.slice(4, 6).toLowerCase()}${s.slice(6)} (centre)` };
  }
  if (/^[A-Za-z0-9/]+$/.test(s) && /\d/.test(s) && /[A-Za-z]/.test(s)) {
    if (!DXCC) return { error: 'callsign data not loaded' };
    const r = locateCall(s);
    if (r.lat === null || r.lon === null) return { error: `no location for ${s.toUpperCase()}` };
    const area = r.entity === 'United States of America' || r.entity === 'Canada' ? ', call-area centre' : '';
    return { lat: r.lat, lon: r.lon, what: `${s.toUpperCase()}: ${r.entity}${area}` };
  }
  return { error: 'give a grid (CM87), a callsign or "lat, lon"' };
}
