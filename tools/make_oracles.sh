#!/bin/sh
# Rebuild both VOACAP reference oracles from scratch into ref/ (untracked).
#   out_r4/voacapl  original single-precision build (same flags as upstream)
#   out_r8/voacapl  float64 build (-fdefault-real-8, no FMA contraction):
#                   the JS port is compared against this one; r4-vs-r8 shows
#                   the original program's own rounding noise.
# Data trees: ref/home/itshfbc (float32 coeff binaries), ref/home_r8/itshfbc.
set -e
cd "$(dirname "$0")/.."; ROOT=$PWD; T=$ROOT/tools; R=$ROOT/ref
COMMIT=c12a98b
mkdir -p "$R"; cd "$R"
[ -d voacapl ] || git clone -q https://github.com/jawatson/voacapl.git voacapl
(cd voacapl && git checkout -q $COMMIT)

# float32 oracle + data tree
"$T/build_voacapl.sh" voacapl/src out_r4
rm -rf home; mkdir -p home/itshfbc
cp -R voacapl/voacapl/itshfbc/* home/itshfbc/
FF="-w -ffixed-line-length-none"
gfortran $FF -o out_r4/coefbinw voacapl/voacapl/itshfbc/coeffs/coefbinw.f
gfortran $FF -o out_r4/fof2binw voacapl/voacapl/itshfbc/coeffs/fof2binw.f
(cd home/itshfbc/coeffs && ../../../out_r4/coefbinw . >/dev/null && ../../../out_r4/fof2binw . >/dev/null || true)

# float64 oracle: promote REAL*4, double the direct-access record lengths
rm -rf build_r8; mkdir build_r8
cp -R voacapl/src/modules voacapl/src/voa_lib voacapl/src/voacapw voacapl/src/hfmufesw voacapl/src/wp10dwin build_r8/
find build_r8 \( -name '*.for' -o -name '*.hdr' -o -name '*.f95' \) -exec perl -pi -e 's/\breal\*4\b/REAL/ig' {} +
perl -pi -e 's/recl=91\*4/recl=91*8/; s/recl=92\*4/recl=92*8/' build_r8/wp10dwin/readant.for
perl -pi -e 's/recl=7904/recl=15808/' build_r8/voacapw/redmap.for
R8="-fdefault-real-8 -fdefault-double-8 -ffp-contract=off"
"$T/build_voacapl.sh" build_r8 out_r8 $R8
rm -rf home_r8; mkdir -p home_r8/itshfbc
cp -R voacapl/voacapl/itshfbc/* home_r8/itshfbc/
sed 's/recl=7904/recl=15808/' voacapl/voacapl/itshfbc/coeffs/fof2binw.f > out_r8/fof2binw.f
gfortran $FF $R8 -o out_r8/coefbinw voacapl/voacapl/itshfbc/coeffs/coefbinw.f
gfortran $FF $R8 -o out_r8/fof2binw out_r8/fof2binw.f
(cd home_r8/itshfbc/coeffs && ../../../out_r8/coefbinw . >/dev/null && ../../../out_r8/fof2binw . >/dev/null || true)
echo "oracles ready: out_r4 out_r8"

# instrumented float64 oracle: writes COMMON-state deltas to $VOA_DUMP
rm -rf build_dbg; cp -R build_r8 build_dbg
python3 "$T/gen_dumpst.py" > build_dbg/voacapw/dumpst.for
python3 "$T/instrument.py" build_dbg
"$T/build_voacapl.sh" build_dbg out_dbg $R8
echo "instrumented oracle: $R/out_dbg/voacapl"

# V8-math variants: same float64 build linked against V8's ieee754 (fdlibm),
# built without FMA contraction, so sin/cos/acos/exp/log/pow... are
# bit-identical to engine/libm.js (its JS port) -> exact equality, on any
# machine. Also used: out_dbgv2 (build_dbg2) and out_plot (build_plot).
"$T/v8math/build.sh"
V8L="$R/v8math/libm_override.o $R/v8math/ieee754.o $R/v8math/shim.o -lc++"
EXTRA_LIBS="$V8L" "$T/build_voacapl.sh" build_r8 out_r8v $R8
EXTRA_LIBS="$V8L" "$T/build_voacapl.sh" build_dbg out_dbgv $R8
echo "V8-math oracles: $R/out_r8v/voacapl $R/out_dbgv/voacapl"
