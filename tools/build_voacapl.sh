#!/bin/sh
# Build a voacapl oracle variant from a source tree, without autotools.
#   ./build.sh <srcdir> <outdir> [extra gfortran flags...]
# e.g. ./build.sh voacapl/src out_r4
#      ./build.sh build_r8 out_r8 -fdefault-real-8 -ffp-contract=off
set -e
SRC=$(cd "$1" && pwd); OUT=$2; shift 2
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
FC=${FC:-gfortran}
BASE="-O2 -w -fno-backslash -ffixed-line-length-none -fno-sign-zero -J $OUT -I $OUT $*"
cd "$OUT"; rm -f *.o *.mod
for f in voacapl_defs.for crun_directory.f95 cversn.f95; do
  $FC $BASE -cpp -c "$SRC/modules/$f"
done
LIBSRC=$(sed -n '/_SOURCES *=/,/^$/p' "$SRC/wp10dwin/Makefile.am" | tr -d '\\' | tr ' \t' '\n\n' | grep '\.for$')
for f in $LIBSRC; do $FC $BASE -c "$SRC/wp10dwin/$f"; done
for d in voa_lib hfmufesw; do
  for f in $(sed -n '/_SOURCES *=/,/^$/p' "$SRC/$d/Makefile.am" | tr -d '\\' | tr ' \t' '\n\n' | grep '\.for$'); do
    $FC $BASE -c "$SRC/$d/$f"; done
done
VSRC=$(sed -n '/_SOURCES *=/,/^$/p' "$SRC/voacapw/Makefile.am" | tr -d '\\' | tr ' \t' '\n\n' | grep '\.for$')
for f in $VSRC; do $FC $BASE -cpp -I "$SRC/voacapw" -c "$SRC/voacapw/$f"; done
$FC $BASE -o voacapl *.o $EXTRA_LIBS
echo "built $OUT/voacapl"
