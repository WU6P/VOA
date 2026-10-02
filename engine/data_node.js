// Node-side loader for the coefficient and antenna data.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
let cached = null;
export function loadData() {
  if (cached) return cached;
  const dir = join(dirname(fileURLToPath(import.meta.url)), '..', 'data');
  cached = {
    coeffs: JSON.parse(readFileSync(join(dir, 'coeffs.json'), 'utf8')),
    antennas: JSON.parse(readFileSync(join(dir, 'antennas.json'), 'utf8')),
  };
  return cached;
}
