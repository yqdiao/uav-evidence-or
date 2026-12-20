#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Reuse all exports and flags of the release build, leave its sources and binary untouched.
echo '#include "../web_kernel.cpp"
#include "strength.h"' > joined.cpp
sed 's/ web_kernel.cpp -o ..\/docs\/map\/kernel.wasm/ -Wl,--export=supportWeb joined.cpp -o enhanced.wasm/' ../build_web.sh | sed '/^cd /d' | sh
