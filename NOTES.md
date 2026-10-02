# Porting notes — traps found in the Fortran

## Build / precision
- Upstream build: `-O2`, no `-fno-automatic`: locals are NOT saved between
  calls unless DATA-initialised or SAVEd. Any read-before-write of a local
  is undefined behaviour; port must not invent a value (check with snan builds).
- All arithmetic is default REAL (float32). gfortran on arm64 contracts
  a*b+c into FMA by default; the r8 oracle disables that (`-ffp-contract=off`).
- Parallel `make -j` races on Fortran .mod files (cant99.mod); build serially.
- Coefficient ASCII has 8 significant digits (e15.8); r4 rounds them to
  float32, r8/JS keep them as parsed doubles.
- Printed input FREQ 11.85 shows as 11.9 in r4 but 11.8 in r8 (float32
  11.85 = 11.8500004). Print-level noise, not a model difference.

## COMMON layout clashes (tools/commons.py)
- `/TWO/`: REDMAP declares `FAKP(29,16,6),FAKMAP(29,16),HMYM(29,16)`, the
  other 11 units declare `P(29,16,8)` over the same storage, and
  `FAKABP(2,6),ABMAP(2,3)` vs `ABP(2,9)`. So P(:,:,7)=FAKMAP, P(:,:,8)=HMYM.
- `/ONE/`: VIRTIM equivalences `COFION(2604)` onto `ESLCOF`, spanning
  ESLCOF..ERCOF (275+427+275+988+441+198 = 2604) as one flat array.
- `/CANTENNA/`: `ARRAY(30,91,20)` in 9 units, `(30,91,22)` in HFAREA and
  SETVARS → AEFF at a different offset there. Benign: neither touches
  ARRAY/AEFF.
- `/CCIRPARM/`, `/OUTFMT/`: prefix/size variants only (OUTFMT KLINE is
  CHARACTER*6 in some units, INTEGER in OUTBOD3/4 — output only).

## Model variants
- `database/version.w32` = `16.1207W`; char 8 selects routines:
  `W` original, `A` Alex Shovkoplyas's CURMUF/SETTXR/SELTXR/SIGDIS,
  `a` Alex's with IONCAP absorption; voacapl `--absorption-mode=W|I|A|a`
  overrides it.
