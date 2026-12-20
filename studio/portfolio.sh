#!/bin/bash
set -eu
cd "$(dirname "$0")"
shasum -a 256 -c portfolio.sha256
mkdir -p ../../tmp/portfolio100
root=$(cd ../../tmp/portfolio100 && pwd)
mkdir -p "$root/baseline" "$root/run" "$root/log"
for f in cases.json solver.js kernel.wasm; do
 git show 0c61ffc:docs/map/$f > "$root/baseline/$f"
done
cp isolated.cjs "$root/"
cp ../docs/map/{cases.json,solver.js,kernel.wasm,highs.js,highs.wasm} "$root/run/"
cp ../docs/map/portfolio.json "$root/run/cases.json"
cp ../docs/map/portfolio.json "$root/baseline/cases.json"
cd "$root"
rep=$1
shift
for mode in "$@"; do
 pids=""
 for i in 0 1 2 3 4 5 6 7; do
  docker run --rm --network none --read-only --cpuset-cpus "$(((i+4*(rep-1))%8))" -v "$root:/data:ro" -w /data node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400 node isolated.cjs "$mode" "$i" 300 "$rep" > "log/$mode-$rep-$i" &
  pids="$pids $!"
 done
 status=0
 for pid in $pids; do wait "$pid" || status=1; done
 [ "$status" = 0 ] || exit 1
done
