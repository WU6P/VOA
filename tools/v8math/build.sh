#!/bin/sh
# Build V8's src/base/ieee754.cc (fetched for node's V8 version) into
# ref/v8math/v8math.a, with -ffp-contract=off: no multiply-add is fused into
# an FMA, so it computes exactly what engine/libm.js (a JavaScript port of
# the same file; JS never fuses) computes, on any machine.
# (node's own V8 is built with fusing on arm64 macOS and without on x86, so
# Math.* itself differs by platform; that is why the engine uses libm.js.)
set -e
cd "$(dirname "$0")/../.."; R=ref/v8math; mkdir -p $R/src/base
V=$(node -p "process.versions.v8.split('.').slice(0,2).join('.')")
for f in src/base/ieee754.cc src/base/ieee754.h src/base/overflowing-math.h; do
  [ -f $R/$(basename $f) ] || curl -sfL "https://raw.githubusercontent.com/v8/v8/refs/heads/$V-lkgr/$f" -o $R/$(basename $f)
done
cp $R/ieee754.h $R/overflowing-math.h $R/src/base/
printf '#pragma once\n' > $R/src/base/build_config.h
printf '#pragma once\n#define V8_BASE_EXPORT\n' > $R/src/base/base-export.h
cat > $R/src/base/macros.h <<'H'
#pragma once
#include <cstdint>
#include <cstring>
#define V8_WARN_UNUSED_RESULT
#define V8_INLINE inline
#define V8_NOINLINE
#define V8_LIKELY(x) (x)
#define V8_UNLIKELY(x) (x)
#define DCHECK(x) ((void)0)
#define DCHECK_EQ(a,b) ((void)0)
#define USE(...) ((void)0)
template <class D, class S> inline D bit_cast(S const& s) { D d; std::memcpy(&d, &s, sizeof d); return d; }
namespace v8 { namespace base { using ::bit_cast; } }
H
clang++ -std=c++17 -O2 -ffp-contract=off -I$R -c $R/ieee754.cc -o $R/ieee754.o
clang++ -std=c++17 -O2 -ffp-contract=off -I$R -c tools/v8math/shim.cc -o $R/shim.o
if otool -tv $R/ieee754.o 2>/dev/null | grep -qE 'fn?m(add|sub)' || objdump -d $R/ieee754.o 2>/dev/null | grep -qE 'vfn?m(add|sub)'; then
  echo "ieee754.o contains FMA instructions" >&2; exit 1
fi
clang -O2 -ffp-contract=off -c tools/v8math/libm_override.c -o $R/libm_override.o
rm -f $R/v8math.a; ar rcs $R/v8math.a $R/ieee754.o $R/shim.o $R/libm_override.o
echo "built $R/v8math.a"
