#!/bin/bash
set -eu
cd "$(dirname "$0")"
root=${DEFICIT_DIR:-../../../tmp/deficit-v1}
mkdir -p "$root/run" "$root/log"
root=$(cd "$root" && pwd)
image=node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
files=(trial.cjs ../../docs/map/highs.js ../../docs/map/highs.wasm start.json cases.json kernel.wasm ../../docs/map/deficit_solver.js batch.sh)
if [ -f "$root/hashes" ]; then
 shasum -a 256 -c "$root/hashes"
else
 shasum -a 256 "${files[@]}" > "$root/hashes"
fi
cp trial.cjs "$root/"
cp ../../docs/map/{highs.js,highs.wasm} start.json cases.json kernel.wasm "$root/run/"
cp ../../docs/map/deficit_solver.js "$root/run/solver.js"
modes=(focus deficit fixed weak noD keepPrice)
shiftBy=0
for sec in 15 60 120; do
 for rep in 1 2; do
  for order in 0 1 2 3 4 5; do
   step=$order
   if [ "$rep" = 2 ]; then step=$((5-order)); fi
   pids=""
   for i in 0 1 2 3 4 5 6 7; do
    mode=${modes[$(((step+i+shiftBy)%6))]}
    out="$root/log/$mode-$sec-$rep-$i"
    if [ -s "$out" ] && tail -1 "$out" | grep -q '"verifiedUB"'; then continue; fi
    if [ -f "$out" ]; then echo "Incomplete prior log: $out" >&2;exit 1;fi
    docker run --rm --network none --read-only --cpuset-cpus "$(((i+4*(rep-1))%8))" -v "$root:/data:ro" -w /data "$image" node trial.cjs "$mode" "$i" "$sec" "$rep" > "$out" &
    pids="$pids $!"
   done
   status=0
   for pid in $pids; do wait "$pid" || status=1; done
   [ "$status" = 0 ] || exit 1
   echo "$(date -u) finished $sec $rep $order"
  done
 done
 shiftBy=$((shiftBy+2))
done
