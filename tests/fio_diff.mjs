// Differential check of engine/fortran.js output formatting vs gfortran.
// node tests/fio_diff.mjs [n]
import { execFileSync } from 'node:child_process';
import { writeFileSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fmt, nint } from '../engine/fortran.js';

const N = +(process.argv[2] || 20000);
let seed = 12345;
const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
const specs = ['(F6.2)', '(F5.0)', '(F4.1)', '(F7.3)', '(F3.2)', '(F10.4)', '(F5.1)', '(E12.4)', '(ES12.3)', '(ES25.17E3)', '(E15.8)', '(I5)', '(F8.1)', '(F6.3)', '(F9.2)'];
const vals = [];
for (let i = 0; i < N; i++) {
  const r = rnd();
  let v;
  if (r < 0.3) v = (rnd() - 0.5) * 10 ** Math.floor(rnd() * 8 - 3);
  else if (r < 0.6) v = Math.round((rnd() - 0.5) * 2000) / (2 ** Math.floor(rnd() * 6)); // exact ties
  else if (r < 0.8) v = Math.round((rnd() - 0.5) * 200000) / 1000;   // 3-dec decimals
  else v = (rnd() - 0.5) * 1e-3;
  vals.push(v);
}
const dir = mkdtempSync(join(tmpdir(), 'fio'));
writeFileSync(join(dir, 'v.txt'), vals.map((v) => v.toPrecision(17)).join('\n') + '\n');
const prog = `      program t
      real*8 v
      character*20 sp(${specs.length})
      data sp/${specs.map((s) => "'" + s + "'").join(',')}/
      open(1,file='v.txt')
      do i=1,${N}
      read(1,*) v
      do j=1,${specs.length}
      if (sp(j)(2:2).eq.'I') then
        write(*,sp(j)) nint(v)
      else
        write(*,sp(j)) v
      end if
      end do
      end do
      end
`;
writeFileSync(join(dir, 't.f'), prog);
execFileSync('gfortran', ['-w', '-fno-sign-zero', '-ffixed-line-length-none', '-o', join(dir, 't'), join(dir, 't.f')]);
const ref = execFileSync(join(dir, 't'), { cwd: dir, maxBuffer: 1 << 28 }).toString().split('\n');
let bad = 0, k = 0;
for (const v of vals) {
  for (const sp of specs) {
    const got = sp.startsWith('(I') ? fmt(sp, nint(v))[0] : fmt(sp, v)[0];
    const exp = ref[k++];
    if (got !== exp) { if (bad++ < 15) console.log('MISMATCH', sp, v.toPrecision(17), JSON.stringify(exp), JSON.stringify(got)); }
  }
}
function roundHalfAway(v) { return Math.sign(v) * Math.round(Math.abs(v)); }
console.log(`${vals.length * specs.length} formatted values, ${bad} mismatches`);
process.exit(bad ? 1 : 0);
