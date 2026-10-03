// Golden parity: other cases (see tests/golden_lib.mjs, tools/make_golden.py)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { golden, check } from './golden_lib.mjs';

for (const c of golden.cases.filter((c) => c.kind !== 'deck')) {
  test(c.id, () => {
    const d = check(c);
    if (d.length) assert.fail(d.join('\n'));
  });
}
