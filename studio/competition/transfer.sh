#!/bin/bash
set -eu
cd "$(dirname "$0")"
root=${TRANSFER_DIR:-../../../tmp/transfer_v1}
mkdir -p "$root/run" "$root/log"
root=$(cd "$root" && pwd)
cp ../../docs/map/{highs.js,highs.wasm} cases.json "$root/run/"
cp enhanced.wasm "$root/run/kernel.wasm"
python3 -B transfer.py "$root/run"
image=node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
for rep in 1 2; do
 pids=""
 for i in 0 1 2 3 4 5 6 7; do
  test ! -e "$root/log/transfer-120-$rep-$i"
 done
 for i in 0 1 2 3 4 5 6 7; do
  docker run --rm --network none --read-only --cpuset-cpus "$(((i+4*(rep-1))%8))" -v "$root:/data:ro" -w /data "$image" node trial.cjs transfer "$i" 120 "$rep" > "$root/log/transfer-120-$rep-$i" &
  pids="$pids $!"
 done
 status=0
 for pid in $pids; do wait "$pid" || status=1; done
 [ "$status" = 0 ] || exit 1
 echo "$(date -u) finished transfer 120 $rep"
done
