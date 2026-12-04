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

## Upstream quirks reproduced on purpose (16.1207W / voacapl c12a98b)
- `set_magnetic_pole`: default file path is `root//'database'` with no
  separator, so `database/north_pole.txt` (79.5N) is never read and the
  built-in 78.5N 69.0W is always used.  voacap.com runs voacapl, so it uses
  78.5N too.  JS default = 78.5/-69.0 (overridable).
- `FDIST` label 160 (changed by G. Hand 1997): `IF(abs(DHOPKM-GDFLX).le..001)
  go to 145` skips the mode when distances MATCH and records it when they
  differ -- the inverse of the original IONCAP `IF(DHOPKM-GDFLX) 145,165,145`.
  Only reachable on flat reflectrix segments.
- `SELTXR_orig`: when the first mode is < 0.9 hop it advances LTXRGM but
  keeps XHPM/IHOP computed for mode 1.
- `SETTXR_orig` indexes GYZ by control-area K (Alex's version maps via LX).
- `ESREG` RETURNs after presetting slots 6-7; the Es-F mode code is dead.
- `ALOSFV` keeps DATA-initialised A(3) across calls (SAVE semantics); CF may
  be read before set when no E-layer height exceeds HTMUF(1).
- `INMUF` compacts modes into slots 1..INUM but never clears INUM+1..6, so
  stale modes from the previous hop can survive into REGMOD.
- `IONGAIN2` (IONCAP curtain, type 26): `IF(abs(DELTA-PIO2).gt.0001)` --
  `0001` is the INTEGER 1, not .0001, so every elevation above ~32.7 deg
  (within 1 rad of vertical) is forced to floor + SOK (= -30 + elements per
  bay, e.g. -26 dB).  Clearly a typo for .0001; reproduced.
- `IONGAIN2` has a blanket SAVE: X is read on the DELTA<=0 path (monopole /
  vertical-LP efficiency) so the 0-degree gain depends on the previous call.
- `GENOIS` with MONTH-card year " 2089" switches to the pre-2007 GENOIS_old.

## JS state safety
- Every COMMON-block object is `Object.seal`ed: a misspelled member (e.g.
  SYGU vs the canonical SXGU in /ANOIS/) throws instead of silently creating
  a new property.  Found 2 such bugs on first run (SXGU/SXGL, GH_IPFG.IPFG).

## Exact parity via V8 math (tools/v8math)
- Residual differences vs the r8 oracle were all last-bit libm differences
  (macOS libm vs V8's fdlibm), occasionally amplified by integer
  truncation at exact ties: e.g. long-path HN(1)=0.5*GCD/(DR+DT) is exactly
  3.0 in exact arithmetic when both ends use the inserted over-the-MUF mode
  (GDFLX=GCDKM/XHOP); a 1-ulp acos difference in GCD flipped NHP 3 -> 2.
- Fix: oracle variants r8v/dbgv link V8's src/base/ieee754.cc (same version
  as node).  (Until 2026-12-03 it was compiled with clang's default FMA
  fusion to match node's Math.* on this Mac, and pow was left to the
  platform libm. That only held on arm64 macOS: see "Same bits on every
  platform" below. Now it is built with -ffp-contract=off and the engine
  uses engine/libm.js.)
- GCC folds sin(x)/cos(x) pairs into cexpi -> cexp(0+ix) on Darwin, which
  bypasses sin/cos overrides; cexp is overridden too.
- Result: full COMMON state bit-identical (rtol=0) on random circuits.

## Same bits on every platform: engine/libm.js (2026-12-03)
- The first GitHub CI run ever (ubuntu x86-64) failed 56 golden deck tests
  with "state digest differs"; all 137 passed on the Mac. Reproduced in
  docker: Linux x86-64 46 deck failures, Linux arm64 29, also with the Mac's
  exact node version. A Math.* trace of one failing deck found 1-ulp
  differences in log, log10, atan and pow only.
- Cause: Math.* is not specified to the last bit. node builds V8's
  ieee754.cc with clang's default FMA contraction on arm64 macOS (292 fused
  multiply-adds in the object file) and without FMA on x86-64, and its
  Math.pow is the platform libm's pow. The golden files held the arm64-macOS
  bits.
- Fix: engine/libm.js is a line-for-line JS port of ieee754.cc (sin, cos,
  tan, asin, acos, atan, atan2, exp, log, log10, legacy::pow). JavaScript
  never fuses, so it equals the C built with -ffp-contract=off. The oracle's
  ref/v8math is now built that way (tools/v8math/build.sh refuses an object
  with FMA instructions), libm_override.c also overrides pow, and every
  Math.<fn> call in engine/ goes through libm.js (797 call sites; a test
  fails if one comes back).
- Checks: JS port vs the C on 1.43M inputs (ranges, multiples of pi/2 and
  the large-argument reduction, |x| near 1, exp/pow thresholds, subnormals,
  specials): 0 differences; the JS port gives the same bits on macOS arm64,
  Linux x86-64 and Linux arm64. tests/libm.test.mjs keeps 25,906 of these
  as bit vectors (tools/v8math/libm_golden.py), so it needs no compiler.
  Mutations: reassociating one kernel_cos expression or changing a pow shift
  fails it.
- Golden regenerated from the rebuilt oracles: inputs identical, 58 of 128
  cases changed, only state digests (52) and .dst plot bytes (6); no printed
  output changed. npm test 137/137 on macOS arm64, Linux x86-64 and Linux
  arm64 (docker node:24).
- Cost: libm.js is 2-10 ns slower per call than native Math (pow ~57 ns);
  the engine over the golden decks and area runs is ~4% slower (15.5 s vs
  14.9 s).
- deck-066's state digest from the dbg oracle differs between oracle runs
  (seen before this change too; probably an uninitialised Fortran local in
  the dump). The JS engine is deterministic; if a regeneration ever fails
  only deck-066, regenerate again.

## Operator association trap: `**2` inside products
- Fortran `A*B**2` is `A*(B*B)`; writing it as `A*B*B` in JS gives
  `(A*B)*B`, which rounds differently.  Caught by the exact-state fuzz on
  HFMUFES type 47 (0.001 dB flips after F7.3 rounding); then a regex audit
  of every `X*Y*Y` chain against the Fortran found 10 such spots, all in
  mufes.js.  Explicit `X*X*Y` in the Fortran is fine as written.
- Continuation-line constant trap: ONEJ `... - 2.2` / `13203E-4)` is
  2.23203E-4 (column 6 is the continuation marker).  I had transcribed
  2.213203E-4; found via the exact-state fuzz + a standalone antenna driver
  (tools/antdrv/), then tools/constcheck.py was written to check every real
  literal of every ported routine against the JS (4 leftovers, all benign).
- READANT reads type-13/14 tables through `EQUIVALENCE (gains, gain_type11)`,
  so every row read also overwrites COMMON /CTYPE11G/ (last row wins).
  Reproduced so full-state parity holds.
- MUFESGAN's `DATA XI/HH` initialises COMMON /WAITS/ at program load, not at
  first call: the dump shows them even when no HFMUFES antenna is used.
- INVCON (type 48) keeps IAN/IFR from the previous call when no bracket
  is found (elevation > 90 never happens; frequency > 30 cannot either).

## All 30 METHODs (2026-10-02)
- OUTANT's FORMAT 500 is `1H<FF>,32X,...`: a literal form-feed byte inside
  a Hollerith (invisible with plain `cat`).  Every routine was scanned for
  control bytes; that is the only one.
- HFMUFS: METHOD 13-15 (`ITRUN=6`) does `GO TO 100` = read the next deck
  block, abandoning the month loop (my first port only left the frequency
  loop).
- GPHBOD walks COMMON /TIME/ IT itself (IT=1..25), so after any line-printer
  graph IT is left changed; part of the dumped state.
- TABBOD's format pieces IFMT(26) are SAVEd; IFMT(3) is only set on the
  heading pass.  OUTALL patches its DATA-initialised format strings in
  place (implicit SAVE) with internal WRITEs.
- OUTGRAPH extra plots: LUF graphs (ITRUN=8 methods) are only drawn when
  the run itself was ITRUN 7 or 8.  Negative methods (alternate output
  file) are not ported (NotPorted).
- fuzz.py --rich varies TIME (incl. wrap and step 0), several months,
  LINEMAX, OUTGRAPH cards and second EXECUTE blocks.

## Area coverage (2026-10-02)
- Each month's deck (voaareax.daN) runs in the SAME process: COMMONs and
  SAVEd locals carry over between plots (engine: newSession + runFile).
- HFAREA uses its own `DATA D2R/.01745329/` (not /CON/ D2R) and
  `GCDKM.GT.GCDLNG` (point to point uses .GE.).
- DECRED's AREA card reads its 9th field into `itype`, which is COMMON
  /CONTRL/ ITYPE (the FREEFORM flag), not a local.
- ANTINIT2 passes an uninitialised IPERF to GAINORM for the isotrope.  In
  point to point the stack slot holds 0; in the area branch a formatted WRITE
  (libgfortran frames) runs just before, leaving it nonzero, which changes
  UMAX/Z6.  Modelled as antinit2(C, iperfJunk); both pinned by the fuzz.
- Area gains are stored as INTEGER*2 hundredths of a dB (/Careaant/) and
  interpolated by off-azimuth in GAIN; only antenna slots 1 and 2 exist.
- MUFESGAN `STOP` (TIP > X, singular CMPINV) ends the whole process: that
  .vgN is never opened and later months never run (FortranStop).
- Fortran `Iw.m` (minimum digits) was missing from the format interpreter;
  OUTAREA labels (`i3.2` hours) and antenna type names (`#09`) need it.
- /DOS_col/ is never loaded in voacapl (DOScolr commented out), so AREAMAP's
  colour fields are all 'Ignore' except the cities/shading codes.
- libgfortran treats CR before LF as end-of-record on every platform, so the
  CRLF .voa files read like LF ones.
- Upstream infinite loop: CSZ1 with X <= 0 (LOG of a negative / 0/0) never
  converges; reached by a KOP 6 curtain whose vertical spacing is shorter
  than an element (fuzz case area_5_0022: the Fortran unit driver and the
  JS both hang).  The JS now raises FortranHang the moment the ratio is NaN
  (provably permanent), so terminating inputs are unaffected.

## Coverage-guided fuzz (item 4, 2026-10-03)
- tools/coverage.py: gcov build of the oracle (ref/out_cov, -O0) + report of
  unexecuted lines in ported routines.  First run: 82.0% of ported lines.
- fuzz.py --cards writes the cards nothing generated before: user ionosphere
  (SAMPLE/EFVAR/ESVAR/EDP with EXECUTE KRUN 1-3), INTEGRATE, TOPLINES,
  BOTLINES, INFORM, ANTOUT, FREEFORM, FPROB OFF, procedures, GROUP comments,
  invalid and repeated cards.  It found:
  * REAL->INTEGER of NaN is 0 on arm64 (fcvtzs), out-of-range saturates:
    ftrunc/nint now do the same.
  * gfortran MAX/MIN ignore NaN arguments (fmax/fmin): engine uses fmax/fmin.
  * statediff passed NaN-vs-number silently (all NaN comparisons are false);
    fixed, and that exposed more of the above.
  * Arithmetic IF sends NaN to the THIRD label (measured).  tools/nanif.py
    rewrites all 408 arithmetic IFs as IF(XNANCK(DBLE(e),id)) to log which
    ever see NaN (40 under the card fuzz); each JS translation checked and
    the wrong ones fixed via aif() (GETHP/XLIN rewritten label by label).
  * CHARACTER COMMON members start as NUL bytes (printed as such).
  * INFORM was parsed but its effects were not ported: SELTXR bit 4 changes
    the computation; ~30 unit-99 debug WRITEs now go to fort.99 (compared).
    Two of them are upstream crashes: LUFFY short-path passes IMON(MONTH)
    to F4.0, INMUF "INMUF3" passes MODZ(1) to I1 -> libgfortran runtime
    error (exit 2); FortranRuntimeError models it (records completed before
    the error stay, the partial one is lost; voacapx.out keeps what was
    written).
  * libgfortran prints Inf/-Inf/NaN as Infinity/Inf/NaN depending on width.
  * ALOSFV's stale CF (E-layer loop never computes it) is register d9, which
    no routine between main and ALOSFV uses: the stale value is the
    process-startup d9 (0), not the previous call's CF.
  * FINDF prints ICUSPSKP/SKPSPH/ICUSPMAX that may be unset in the current
    call (stack garbage such as 4096): masked in the fort.99 comparison.

## Absorption modes (item 1, 2026-10-03)
- --absorption-mode=W|I|A|a sets VERSN(8:8).  'A'/'a' select the "Alex"
  variants of CURMUF/SELTXR/SETTXR/SIGDIS; 'I'/'a' skip the ABIY >= 0.1
  floor in SIGDIS.  The Alex routines differ from the originals only in:
  sample-area remapping LX(K) (CURMUF 2,3,4; SIGDIS/SETTXR 1,3,5), SETTXR
  zeroing HPFLX of bad modes (a COMMON write) and SELTXR picking the first
  HPFLX >= 70 mode (keeping a stale LTXRGM if none).  Implemented as flags
  in the original functions; all four modes exact-state identical.

## Remaining features (item 2, 2026-10-03)
- REDAILY: MONTH 10.15 = daily foF2 from fof2daly.asc (9 harmonic sets;
  the r8 .bin is just list-directed REAL*8 of the ASCII, built from ASCII).
- RUNFREQS (FREL(1) < 0): mode is DATA 1 and never changes, so the sweep is
  2-10, 11-20, 21-30 MHz.
- METHOD 23 split output (LINBYP < 0 -> units 71-88) is dead code: DECRED
  only sets LINBYP to 0 or 1.
- LU16 (AUXOUT, negative OUTGRAPH methods) is never OPENed: gfortran writes
  fort.16 in the cwd.  Now compared by the fuzz.
- Distance/time plots (HFMUFS2): OUTTOP prints one page only; HFMUFS2 counts
  frequencies into /cnfreqs/ and leaves /TON/ NF stale (LUFFY reads NF);
  DAZEL mode 1 floors ARG at 0 (DAZEL1 at 0.0001); OUTBOD4 writes NHP without
  IABS.  The .dst records (recl 108/96) only fit REAL*4: the r8 oracle
  variant ref/out_plot widens them to 212/188 bytes (harness-only change);
  .out, .idx and .dst are compared byte for byte (tools/fuzz_plot.py).
- Batch: run-directory paths are cut at 50 characters (lcount(...,50)) and
  VOACAP.DEF is looked up at run_dir minus 3 chars + 'database', so under
  --run-dir the defaults are never copied.  formfeed='\n\f' under
  -fno-backslash into CHARACTER*1 is a backslash: batch output pages start
  with '\'.  BATCH_S matches 'EXECUTE   ' in columns 1-10 only.

## S/I, CIRAF zones, area models, area batch (item 3, 2026-10-03)
- S/I (METHOD > 200): HFMUFS opens unit 18 at run_dir(1:lcount(run_dir,50))
  + fileout with '.si' as its last 4 characters. A run directory longer than
  50 characters makes that OPEN fail (runtime error, exit 2). The flag is
  never reset, so every later run in the process is S/I too. OUTBOD's rows
  17/18 become N dl / N du. runDeck returns the unit-18 text as `si`.
- ZONES: rdCIRAF reads database/cirafp.911 from run_dir(1:n-3), i.e. only
  voacapl's own itshfbc/run layout finds it. Then it opens cirafp.max, which
  voacapl does not ship. The PAUSE that follows ends the job when stdin is at
  EOF. That is the default (`stopped`); opts.cirafGo carries on as if
  someone typed "go". cirafp.max's contents are never used.
- parse_zones/pzones: tokens are cut at commas starting from column 2, so a
  leading comma belongs to the first token. A blank is a "quadrant"
  character. In N-M the one-digit check reads n(inum), the second number's
  length, for both numbers. WRITE(zones,'(i2,2x)') must be blank-padded to 4.
- HFCIRAF keeps the CIRCUIT transmitter, uses the point's longitude as given
  (no +360) and tests long path with .GE. GCDLNG (HFAREA uses .GT. twice).
  OUTCIRAF = OUTAREA without ANGLER, with raw RLATD/RLONGD and |beam|.
- AREAMAP models: under voacapl "ICEPAC"/"REC533" only change the deck
  format. The VOACAP engine runs it anyway, and REC533 cards come back as
  NAME IDENTIFIER ERRORS. Qindexs is a REAL read with I7: a runtime error.
  'map' writes the three header lines only. Frequencies <= 0.5 read
  run_dir/areafreq.dat (the database fallback lacks a separator). A crash
  inside AREAMAP keeps the .daN files written so far.
- LISTIN's NCARD is DATA-initialised (static). Once a file has a bad card
  name, every later file in the process (area .daN, batch) is refused too.
- Area batch (voaareaw.cir): fileNumCtr is never reset between .voa files.
  After the first file, each file runs .da1, then .da<counter>, which
  usually doesn't exist (e.g. a 3-month file gives .vg1 and .vg3).
- A file with no records is empty (runFile no longer returns "\n").
- Not portable: REC533/ICEPAC proper are not in voacapl. Harris antennas
  (type >= 90) execute an external anttypXX program that voacapl doesn't
  ship.
- Proof: tools/fuzz_ciraf.py (kinds si, zones, area, model, abatch).
  Each case runs in a fresh /tmp/ciXXXX/run with a database sibling, with
  and without a dummy cirafp.max.

## Golden tests (item 5, 2026-10-03)
- tests/golden/golden.json.gz: 128 fixed-seed cases from the fuzz
  generators, with the oracle outputs. 57 of them also store a digest of the
  full state dump.
- The digest replays the delta-encoded dump. At each checkpoint it hashes the
  tag, then 'BLOCK NAME i bits' for every variable whose value really
  changed, sorted. NaN equals NaN and -0 equals 0, because JS prints NaN at
  every checkpoint while its toExponential drops the sign of -0. Python
  (tools/make_golden.py) and JS (tests/golden_lib.mjs) compute it the same
  way.
- A case that sets C.ub (stack garbage in the Fortran) skips the state
  digest, as the fuzzers do; its output text is still compared.
- `node --test tests/` fails on Node 24 (a directory is not a test file), so
  npm test globs 'tests/*.test.mjs'.

## REAL*4 drift (item 6, 2026-10-03)
- tools/drift.py runs the same inputs through out_r4 and out_r8v and
  compares the printed cells. The unit of the last printed digit is
  inferred from each cell, so a rounding flip counts as 1 unit.
- Result (DRIFT.md): rounding flips nearly everywhere. SNR jumps of more
  than 1 dB come either from a different ray (TANGLE/MODE/V HITE/DELAY
  change) or sit far above the MUF, below -250 dB.
- Area .vg parsing must keep only nf=1 grid rows (170 chars). Area METHODs
  such as 25 print whole p2p tables into the .vg.

## Ham inputs (item 8, 2026-10-03)
- web/hamloc.js is a line-for-line port of hamcore/locate.py: locate_call,
  maiden_to_latlon, parse_qth. web/ham/{dxcc,itu}.json are verbatim hamcore
  copies (tools/sync_hamcore.py, hashes in web/ham/SOURCE). hamcore builds
  its DXCC map from entity prefixes first, then `lookup`; logan's logcore.js
  uses `lookup` only, so it is not the right file to copy.
- tests/hamloc.test.mjs compares against hamcore's own answers for 2614 calls
  (2500 real RBN calls plus the call-area-split cases). All identical.
- 2026-12-03, hamcore 1.1.0: locateCall now ports hamcore cty.locate_call
  (AD1C cty.dat first: call-area and island splits, WAE countries, exact
  calls, KG4 + 3 letters = USA); the old locate_call stays as locateCallDxcc,
  the fallback for the 3 golden calls cty.dat cannot place. web/ham/cty.json
  (542 KB) is loaded with the other tables and inlined in the one-file build
  (3.7 -> 4.2 MB). The golden file holds both answers for 2646 calls; both
  match hamcore exactly. Against the old answers 132 calls change: KG calls
  out of Guantanamo, NP4/WP3 to Puerto Rico, T4 to Cuba, UK home nations,
  bare R-digit calls now placed, IT9 in Sicily and TA1 in European Turkey
  (WAE coordinates), and three Hawaii calls whose holders now live on the
  mainland (cty.dat exact entries; the page locates a station today, so
  exact entries are always used).
- A 24-hour area run is one .voa with 24 plots (Hours 1..24). runArea's
  opts.onVg streams each .vgN to the page. Each plot is byte-identical to
  the single-hour run (checked for all 24 hours).
- tools/web_check.mjs drives the page in headless Chrome (CDP helpers from
  ../clickthrough): locators, presets, a p2p run and the animation.

## Offline single file (item 9, 2026-10-03)
- tools/build_single.mjs bundles the ES modules itself, with no
  dependencies. Each module becomes a function. Exported functions go onto
  `exports` before the module's imports run, and consts/classes/`export {}`
  are exposed as getters. That is enough for the one import cycle (luffy ->
  output2 -> output -> plots -> luffy). Any import/export form it doesn't
  know, or a moved patch target, fails the build.
- Workers don't support import maps, so a data:/blob module graph can't
  work there. Instead the worker is a classic script kept in
  `<script type="text/plain">` and started from a Blob URL. If that fails
  (onerror or throw), the same source runs in the page via
  `new Function('self', src)`. `?inpage=1` forces the in-page path for tests.
- fetch() is shadowed inside each bundle by a table of the inlined JSON.
- Checked: the bundled engine is byte-identical on 25 golden decks and 4 area
  runs (tests/single_build.test.mjs). Both engine paths pass web_check from
  file:// in headless Chrome. No src/href/http appears outside the scripts.
