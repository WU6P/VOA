// Antenna gain tables: ANTCALC (voacapw/antcalc.for) and the antenna
// library (wp10dwin/*.for).  ANTCALC computes, for each ANTENNA card, gains
// at 30 frequencies x 91 elevation angles toward the other terminal and
// writes them to gainNN.dat as F7.3 text; DECRED reads them back.  The port
// writes and re-reads the same text so the model sees the same 0.001 dB
// rounding.
import { fmt, readFmt, readList, nint, ftrunc } from './fortran.js';
import { unit } from './input.js';
import { antinit2, antcal } from './ccir.js';
import { ioninit, iongain } from './ioncap.js';
import { mufesint, mufesgan } from './mufes.js';

// ------------------------------------------------------------- DAZEL0
// Great-circle azimuth (deg) and distance (km); double precision in Fortran.
export function dazel0(ZTLAT, ZTLON, ZRLAT, ZRLON) {
  const RERTH = 6370.0, DTOR = 0.01745329252, RTOD = 57.29577951;
  const ZTHT = 0., ZRHT = 0.;
  let TLATS = ZTLAT, TLONS = ZTLON, THTS = ZTHT * 1.0E-3;
  let RLATS = ZRLAT, RLONS = ZRLON, RHTS = ZRHT * 1.0E-3;
  if (TLATS <= -90.) TLATS = -89.999;
  if (TLATS >= 90.) TLATS = 89.999;
  if (RLATS <= -90.) RLATS = -89.999;
  if (RLATS >= 90.) RLATS = 89.999;
  if (Math.abs(Math.abs(TLONS - RLONS) - 180.) <= .001 && Math.abs(TLATS + RLATS) <= .002) {
    RLATS = RLATS + .1;
    if (RLATS >= 90.) RLATS = 89.9;
  }
  const DELAT = RLATS - TLATS;
  const ADLAT = Math.abs(DELAT);
  let DELON = RLONS - TLONS;
  if (DELON - (-180.0) < 0) {
    do { DELON = DELON + 360.0; } while (DELON - (-180.0) < 0);
  } else {
    while (DELON - 180.0 > 0) DELON = DELON - 360.0;
  }
  const ADLON = Math.abs(DELON);
  const DELHT = RHTS - THTS;
  let ZTAZ, GC;
  if (ADLON - 1.0E-5 <= 0) {
    if (ADLAT - 1.0E-5 <= 0) return { az: 0.0, dgc: 0.0 };
    ZTAZ = DELAT - 0.0 <= 0 ? 180.0 : 0.0;
    GC = ADLAT * DTOR;
  } else {
    let WLAT, ELAT;
    if (DELON - 0.0 <= 0) { WLAT = RLATS * DTOR; ELAT = TLATS * DTOR; }
    else { WLAT = TLATS * DTOR; ELAT = RLATS * DTOR; }
    let SDLAT = Math.sin(0.5 * ADLAT * DTOR);
    const SDLON = Math.sin(0.5 * ADLON * DTOR);
    const SADLN = Math.sin(ADLON * DTOR);
    const CWLAT = Math.cos(WLAT);
    const CELAT = Math.cos(ELAT);
    const P = 2.0 * (SDLAT * SDLAT + SDLON * SDLON * CWLAT * CELAT);
    const SGC = Math.sqrt(P * (2.0 - P));
    SDLAT = Math.sin(ELAT - WLAT);
    const CWAZ = (2.0 * CELAT * Math.sin(WLAT) * SDLON * SDLON + SDLAT) / SGC;
    const SWAZ = SADLN * CELAT / SGC;
    const WAZ = Math.atan2(SWAZ, CWAZ) * RTOD;
    const CEAZ = (2.0 * CWLAT * Math.sin(ELAT) * SDLON * SDLON - SDLAT) / SGC;
    const SEAZ = SADLN * CWLAT / SGC;
    let EAZ = Math.atan2(SEAZ, CEAZ) * RTOD;
    EAZ = 360.0 - EAZ;
    ZTAZ = DELON - 0.0 <= 0 ? EAZ : WAZ;
    const CGC = 1.0 - P;
    GC = Math.atan2(SGC, CGC);
    void DELHT;
  }
  return { az: ZTAZ, dgc: GC * RERTH };
}

// ------------------------------------------------------------- READANT
// Reads antennas/<file>; sets CCIRPARM (parm, modegain, gainmax...), type-11
// table, design frequency.  Returns description.
export function readant(C, filename) {
  const S = C.S, P = S.CCIRPARM;
  const alf = filename.replace(/ /g, '');           // RBLANKC removes ALL blanks
  const nch = alf.length;
  if (nch <= 2 || alf[nch - 1] === '/') {
    P.PARM[1] = 0; P.PARM[2] = 0;
    P.MODEGAIN = 0;
    S.DESIGNFREQ.FREQDESIGN = 0.;
    return '0 dB gain';
  }
  const text = C.data.antennas[alf];
  if (text == null) throw new Error('Error OPENing antenna file=' + alf);
  const u = unit(text.split('\n'));
  const description = (u.lines[u.i++] ?? '').replace(/\r$/, '').padEnd(70).slice(0, 70);
  const n = ftrunc(readList(u, 1)[0]);
  for (let i = 1; i <= n; i++) P.PARM[i] = readList(u, 1)[0];
  for (let i = n + 1; i <= 20; i++) P.PARM[i] = 0.;
  const jant = nint(P.PARM[2]);
  P.MODEGAIN = 0;
  if ((jant >= 1 && jant <= 4) || jant === 8 || jant === 9) {
    P.MODEGAIN = 1;
    const a = readList(u, 3), b = readList(u, 3);
    // GAINMAX(3,2)
    for (let i = 1; i <= 3; i++) { P.GAINMAX[i] = a[i - 1]; P.GAINMAX[i + 3] = b[i - 1]; }
  } else if (jant >= 5 && jant <= 7) {
    P.MODEGAIN = 2;
    const v = readFmt(u, '(10x,10f6.2)', 30);
    for (let i = 1; i <= 30; i++) P.GAINMAXB[i] = v[i - 1];
  } else if (jant === 10) {
    P.MODEGAIN = 2;
    for (let ifreq = 2; ifreq <= 30; ifreq++) {
      const v = readFmt(u, '(10x,f6.2,(t19,10f6.2))', 91);
      P.GAINMAXB[ifreq] = v[0];
      for (let e = 1; e <= 90; e++) S.GAIN_10.GAIN10[e + 90 * (ifreq - 2)] = v[e];
    }
  } else if (jant === 11) {
    const v = readList(u, 91);
    for (let i = 1; i <= 91; i++) S.CTYPE11G.GAIN_TYPE11[i] = v[i - 1];
  } else if (jant === 12) {
    P.MODEGAIN = 3;
    try {
      const v = readFmt(u, '(10x,5f10.3)', 30);
      for (let i = 1; i <= 30; i++) P.GAINMAXB[i] = v[i - 1];
    } catch (e) {
      for (let i = 1; i <= 30; i++) P.GAINMAXB[i] = -99999.;
    }
  } else if (jant === 13 || jant === 14) {
    throw new Error('antenna type ' + jant + ' (gain table file) not ported yet');
  }
  S.DESIGNFREQ.FREQDESIGN = 0.;
  return description;
}

export function antmodel(iant, gain) {
  if (iant === 0) return fmt('(1h+,f5.1,4h dBi)', gain)[0];
  if (iant >= 1 && iant <= 10) return fmt("(8hREC705 #,i2.2)", iant)[0];
  if (iant === 11) return '2-D Table ';
  if (iant === 12) return 'NTIA87-215';
  if (iant === 13) return '3-D Table ';
  if (iant === 14) return '2-D P-to-P';
  if (iant >= 21 && iant <= 30) return fmt("(8hIONCAP #,i2.2)", iant)[0];
  if (iant >= 31 && iant <= 47) return fmt("(8hHFMUFES#,i2.2)", iant)[0];
  if (iant === 48) return fmt("(8hNOSC-95#,i2.2)", iant)[0];
  if (iant >= 90 && iant <= 99) return fmt("(8hExtern #,i2.2)", iant)[0];
  return 'Unknown???';
}

// ------------------------------------------------------------- ANTCALC (point-to-point)
// Processes every ANTENNA card of the deck; writes C.runFiles['gainNN.dat'].
export function antcalc(C, deckLines) {
  const S = C.S, P = S.CCIRPARM;
  let tlat = 0., tlon = 0., rlat = 0., rlon = 0., path = 'S';
  let iexecute = 0;
  const freqarea = new Float64Array(12);
  // first pass: frequencies (only used to detect area mode)
  for (const alf0 of deckLines) {
    const alf = alf0.padEnd(80);
    if (alf.startsWith('AREA      ')) throw new Error('area mode not supported');
    if (alf.startsWith('FREQUENCY $')) readFmt(alf, '(11x,11f6.3)', 11).forEach((v, k) => { freqarea[k + 1] = v; });
    else if (alf.startsWith('FREQUENCY')) readFmt(alf, '(10x,11f5.2)', 11).forEach((v, k) => { freqarea[k + 1] = v; });
  }
  const ztaz = [0, 0, 0];
  for (const alf0 of deckLines) {
    const alf = alf0.padEnd(80);
    if (alf.startsWith('CIRCUIT   ')) {
      const v = readFmt(alf, '(10x,f5.2,a1,3(f9.2,a1),2x,a)', 9);
      [tlat, , tlon, , rlat, , rlon] = v;
      if (v[1] === 'S') tlat = -tlat;
      if (v[3] === 'W') tlon = -tlon;
      if (v[5] === 'S') rlat = -rlat;
      if (v[7] === 'W') rlon = -rlon;
      path = v[8][0] === 'L' ? 'L' : 'S';
    } else if (alf.startsWith('EXECUTE   ')) {
      iexecute = 1;
    } else if (alf.startsWith('ANTENNA   ')) {
      if (iexecute !== 0) throw new Error('Input deck error -- ANTENNA card after EXECUTE.');
      ztaz[1] = dazel0(tlat, tlon, rlat, rlon).az;
      ztaz[2] = dazel0(rlat, rlon, tlat, tlon).az;
      if (path === 'L') {
        ztaz[1] = ztaz[1] + 180.; if (ztaz[1] >= 360.) ztaz[1] -= 360.;
        ztaz[2] = ztaz[2] + 180.; if (ztaz[2] >= 360.) ztaz[2] -= 360.;
      }
      let [itr, idx, minfreq, maxfreq, design_freq, antfile, beam_main, rgain] =
        readFmt(alf, '(10x,4i5,f10.3,1x,a21,1x,f5.1,f10.4)', 8);
      if (itr === 2 && rgain !== 0.) design_freq = rgain;
      const fileant = 'gain' + String(idx).padStart(2, '0') + '.dat';
      const fs = minfreq, fe = maxfreq;
      if (freqarea[2] === 0. && false) { /* area branch unsupported */ }
      const efficiency = new Float64Array(31);
      const antgains = new Float64Array(31 * 92);     // (30,91) -> [f + 30*(e-1)]
      const description = readant(C, antfile + ' '.repeat(19));
      const jant = nint(P.PARM[2]);
      S.DESIGNFREQ.FREQDESIGN = design_freq;
      if (jant === 0) P.PARM[1] = S.DESIGNFREQ.FREQDESIGN;
      const anttype = antmodel(jant, S.DESIGNFREQ.FREQDESIGN);
      if (jant <= 12) {
        for (let ifreq = minfreq; ifreq <= maxfreq; ifreq++) {
          const freq = ifreq;
          P.PARM[5] = freq;
          antinit2(C);
          if (jant === 11) efficiency[ifreq] = P.PARM[3];
          for (let ielev = 0; ielev <= 90; ielev++) {
            antgains[ifreq + 30 * ielev] = antcal(C, beam_main, ztaz[itr], ielev);
          }
        }
      } else if (jant >= 21 && jant <= 30) {           // IONCAP antennas
        const indx = jant - 20;
        const I = ioninit(indx, P.PARM);
        let offazim = ztaz[itr] - beam_main;
        if (offazim < 0.) offazim = offazim + 360.;
        for (let ifreq = minfreq; ifreq <= maxfreq; ifreq++) {
          const freq = ifreq;
          P.PARM[5] = freq;
          for (let ielev = 0; ielev <= 90; ielev++) {
            const delev = ielev * .01745329;
            const [g, e] = iongain(C, indx, offazim, I.asig, I.aeps, I.and, I.anl, I.anh, I.aex, delev, freq);
            antgains[ifreq + 30 * ielev] = g;
            efficiency[ifreq] = e;
          }
        }
      } else if (jant >= 31 && jant <= 47) {           // HFMUFES antennas
        const indx = jant - 30;
        const I = mufesint(indx, P.PARM);
        let offazim = ztaz[itr] - beam_main;
        if (offazim < 0.) offazim = offazim + 360.;
        for (let ifreq = minfreq; ifreq <= maxfreq; ifreq++) {
          const freq = ifreq;
          P.PARM[5] = freq;
          const kas = 0;
          for (let ielev = 0; ielev <= 90; ielev++) {
            const delev = ielev * .01745329;
            const [g, e] = mufesgan(C, indx, kas + ielev, offazim, I.asig, I.aeps, I.and, I.anl, I.anh, I.aex, delev, freq);
            antgains[ifreq + 30 * ielev] = g;
            efficiency[ifreq] = e;
          }
        }
      } else {
        throw new Error('antenna type ' + jant + ' not ported yet');
      }
      let offazim = ztaz[itr] - beam_main;
      if (offazim < 0.) offazim = offazim + 360.;
      const out = [];
      out.push(anttype + description);
      out.push(...fmt('(2f5.0,2f7.2,2f10.5)', fs, fe, beam_main, offazim, P.PARM[4], P.PARM[3]));
      for (let ifreq = 1; ifreq <= 30; ifreq++) {
        const g = [];
        for (let j = 1; j <= 91; j++) {
          if (antgains[ifreq + 30 * (j - 1)] < -99.99) antgains[ifreq + 30 * (j - 1)] = -99.99;
          g.push(antgains[ifreq + 30 * (j - 1)]);
        }
        out.push(...fmt('(i2,f6.2,(t10,10f7.3))', ifreq, efficiency[ifreq], ...g));
      }
      C.runFiles[fileant] = out.join('\n') + '\n';
    }
  }
}
