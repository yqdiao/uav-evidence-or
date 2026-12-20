#!/bin/bash
set -eu
cd "$(dirname "$0")"
root=${JOINT_DIR:-../../../tmp/joint-v1}
mkdir -p "$root/run" "$root/log" "$root/evidence"
root=$(cd "$root" && pwd)
image=node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
files=(trial.cjs ../../docs/map/highs.js ../../docs/map/highs.wasm start.json cases.json kernel.wasm ../../docs/map/joint_solver.js batch.sh)
if [ -f "$root/hashes" ]; then
 shasum -a 256 -c "$root/hashes"
else
 shasum -a 256 "${files[@]}" > "$root/hashes"
fi
cp trial.cjs "$root/"
cp ../../docs/map/{highs.js,highs.wasm} start.json cases.json kernel.wasm "$root/run/"
cp ../../docs/map/joint_solver.js "$root/run/solver.js"
modes=(deficit joint staticJ)
# At each budget and layout every mode appears once in each position.
# Cores rotate between repetitions, but all three paired modes use the same core.
slot=0
for sec in 15 60 120; do
 for rep in 1 2 3; do
  for order in 0 1 2; do
   step=$order
   if [ "$slot" = 1 ]; then step=$((2-order)); fi
   pids=""
   for i in 0 1 2 3 4 5 6 7; do
    mode=${modes[$(((step+i+rep-1+slot)%3))]}
    cpu=$(((i+3*(rep-1)+slot)%8))
    out="$root/log/$mode-$sec-$rep-$i"
    ev="$root/evidence/$mode-$sec-$rep-$i.json.gz"
    if [ -s "$out" ] && [ -s "$ev" ] && tail -1 "$out" | grep -q '"proofEvents"'; then continue; fi
    if [ -f "$out" ] || [ -f "$ev" ] || [ -f "$ev.partial" ]; then
     echo "Incomplete prior log or evidence: $out" >&2;exit 1
    fi
    docker run --rm --network none --read-only --cpuset-cpus "$cpu" \
       -v "$root:/data:ro" -v "$root/evidence:/evidence:rw" -w /data "$image" \
       node trial.cjs "$mode" "$i" "$sec" "$rep" "$((order+1))" > "$out" &
    pids="$pids $!"
   done
   status=0
   for pid in $pids; do wait "$pid" || status=1; done
   [ "$status" = 0 ] || exit 1
   echo "$(date -u) finished $sec $rep $order"
  done
 done
 slot=$((slot+1))
done
