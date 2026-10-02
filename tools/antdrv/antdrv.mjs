// JS twin of tools/antdrv/antdrv.f: node antdrv.mjs kop p1..p20 offazim
import { newState } from '../../engine/state.js';
import { blockData } from '../../engine/blkdat.js';
import { mufesint, mufesgan } from '../../engine/mufes.js';
const a = process.argv.slice(2).map(Number);
const kop = a[0], parm = [0, ...a.slice(1, 21)], offazim = a[21];
const S = newState(); blockData(S);
const C = { S };
const hex = (v) => { const b = new DataView(new ArrayBuffer(8)); b.setFloat64(0, v); return b.getBigUint64(0).toString(16).toUpperCase(); };
const I = mufesint(kop, parm);
const out = [];
for (let ifreq = 2; ifreq <= 30; ifreq++) for (let ielev = 0; ielev <= 90; ielev++) {
  const [g, e] = mufesgan(C, kop, ielev, offazim, I.asig, I.aeps, I.and, I.anl, I.anh, I.aex, ielev * .01745329, ifreq);
  out.push(`${String(ifreq).padStart(4)}${String(ielev).padStart(4)} ${hex(g).padStart(16)} ${hex(e).padStart(16)}`);
}
console.log(out.join('\n'));
