#!/bin/bash
# All four arms use the same solver and development layouts.
set -eu
cd "$(dirname "$0")"
if [ "$#" -lt 2 ]; then
 echo "usage: bash memory.sh {1|2} legacy full noCuts oldElite" >&2
 exit 2
fi
rep=$1
shift
case "$rep" in 1|2) ;; *) echo 'invalid repetition' >&2; exit 2;; esac
for mode in "$@"; do
 case "$mode" in legacy|full|noCuts|oldElite) ;; *) echo 'invalid mode' >&2; exit 2;; esac
done
shasum -a 256 -c memory.sha256
mkdir -p ../../tmp/memory120
root=$(cd ../../tmp/memory120 && pwd)
mkdir -p "$root/run" "$root/log"
cp memory_trial.cjs "$root/"
cp ../docs/map/{solver.js,kernel.wasm,highs.js,highs.wasm} "$root/run/"
cp ../docs/map/elite.json "$root/run/cases.json"
cd "$root"
image=node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
for mode in "$@"; do
 pids=""
 for i in 0 1 2 3 4 5 6 7; do
  docker run --rm --network none --read-only --cpuset-cpus "$(((i+4*(rep-1))%8))" -v "$root:/data:ro" -w /data "$image" node memory_trial.cjs "$mode" "$i" 120 "$rep" > "log/$mode-$rep-$i" &
  pids="$pids $!"
 done
 status=0
 for pid in $pids; do wait "$pid" || status=1; done
 [ "$status" = 0 ] || exit 1
done
