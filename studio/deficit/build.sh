#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Keep release ABI and compiler flags, writing only this experimental WASM.
sed 's/ web_kernel.cpp -o ..\/docs\/map\/kernel.wasm/ -Wl,--export=supportWeb -Wl,--export=deficitWeb kernel.cpp -o kernel.wasm/' ../build_web.sh | sed '/^cd /d' | sh
