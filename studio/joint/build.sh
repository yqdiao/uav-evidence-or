#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Preserve the existing route search exported as jointWeb.
sed 's/ web_kernel.cpp -o ..\/docs\/map\/kernel.wasm/ -Wl,--export=supportWeb -Wl,--export=deficitWeb -Wl,--export=broadcastWeb kernel.cpp -o kernel.wasm/' ../build_web.sh | sed '/^cd /d' | sh
