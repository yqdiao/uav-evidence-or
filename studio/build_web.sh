#!/bin/sh
set -eu
cd "$(dirname "$0")"
ZIG=${ZIG:-zig}
lib=$(dirname "$(command -v "$ZIG")")/lib
"$ZIG" c++ -I "$lib/libcxx/include" -I "$lib/libcxxabi/include" -D_LIBCPP_HAS_NO_VENDOR_AVAILABILITY_ANNOTATIONS -D_LIBCPP_ABI_VERSION=1 -D_LIBCPP_ABI_NAMESPACE=__1 -D_LIBCPP_HARDENING_MODE=_LIBCPP_HARDENING_MODE_NONE -D_LIBCPP_PSTL_CPU_BACKEND_SERIAL -D_LIBCPP_HAS_NO_THREADS -D_LIBCPP_HAS_NO_EXCEPTIONS -D_LIBCPP_DISABLE_VISIBILITY_ANNOTATIONS -target wasm32-wasi -nostdlib++ -lc -O3 -std=c++17 -fno-exceptions -fno-rtti -mexec-model=reactor -Wl,--strip-all -Wl,--export=jointWeb -Wl,--export=pairedWeb -Wl,--export=triplesWeb -Wl,--export=memoryWeb -Wl,--export=batteryWeb -Wl,--export=ngWeb -Wl,--export=deepWeb -Wl,--export=subsetWeb -Wl,--export=layoutsWeb -Wl,--export=forestWeb -Wl,--export=treeWeb -Wl,--export=maskWeb -Wl,--export=statsWeb -Wl,--export=elementaryWeb -Wl,--export=matrices -Wl,--export=bases -Wl,--export=routes -Wl,--export=multipliers -Wl,--export=cuts -Wl,--export=priceWeb -Wl,--export=searchWeb web_kernel.cpp -o ../docs/map/kernel.wasm
