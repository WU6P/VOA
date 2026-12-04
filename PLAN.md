# VOA — VOACAP ported to JavaScript, parity-proven against the Fortran

Goal: an offline, dependency-free JS (browser + node) port of VOACAP's
point-to-point prediction (later: area coverage), proven equivalent to the
original Fortran by differential testing on thousands of random circuits.

## Provenance
- Theory/code: IONCAP (ITS Boulder, Lloyd/Haydon/Lucas/Teters 1975-85) →
  VOACAP (VOA + Greg Hand, NTIA/ITS). US-Government work, not copyrighted.
- Reference source: https://github.com/jawatson/voacapl (Linux port by
  J. A. Watson, CC0 modifications), pinned at commit `c12a98b`.

## Oracles (tools/make_oracles.sh → ref/, untracked)
| variant | build | use |
|---|---|---|
| `out_r4` | upstream flags, REAL*4 | the program as users run it |
| `out_r8` | `-fdefault-real-8 -fdefault-double-8 -ffp-contract=off` | the JS port must match this |
| `out_dbg` | r8 + generated `DUMPST` checkpoints | localise divergence to a routine/variable |
| `out_r8v` / `out_dbgv` | r8 / dbg linked against V8's fdlibm (`ref/v8math`, no FMA contraction, pow included) | **exact** (rtol=0) comparison with the engine, which uses the same functions (`engine/libm.js`) |

r4-vs-r8 differences measure the original's own float32 rounding noise; the
port is only required to be closer to r8 than r4 is.

## Method
1. `tools/commons.py` inventories every COMMON block (layout clashes listed
   in NOTES.md); `commons.json` drives both the Fortran dumper and the JS
   state allocation so names/shapes are identical.
2. Port routine-by-routine in call order (`tools/callgraph.py HFMUFS`:
   92 units / ~6,900 statements for point-to-point, plus antenna library).
3. JS emits the same checkpoint dumps; `tools/statediff.py` reports the
   first diverging variable per checkpoint.
4. Output formatter reproduces `voacapx.out` text exactly → byte-diff.
5. Random-circuit fuzz (paths, months, hours, SSN, freqs, methods,
   antennas) vs r8 with stated tolerances; r4 noise measured alongside.

## Phases
- [x] P0 oracles built (r4/r8/dbg), harness, COMMON inventory
- [x] P1 data: coefficient files → JSON; antenna files
- [x] P2 geometry + ionosphere (REDMAP, GEOM, SANG, GEOTIM, VIRTIM, TIMVAR, EF1VAR, F2VAR, ESIND, IONSET)
- [x] P3 MUF (CURMUF, GENION, LECDEN, ...)
- [x] P4 system performance (LUFFY and its 40 callees) + noise
- [x] P5 antennas: all types 0-14, 21-48 (CCIR 705, IONCAP, HFMUFES/ITS-78, NOSC)
- [x] P6 output: all 30 METHODs byte-identical (incl. OUTGRAPH extra plots)
- [x] P7 fuzz parity campaign (exact state): 5000 p2p + 300 rich + area 600 (see README)
- [x] P8 browser UI (web/, ./start) + area & inverse area coverage
