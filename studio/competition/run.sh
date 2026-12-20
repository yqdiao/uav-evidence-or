#!/bin/bash
set -eu
cd "$(dirname "$0")"
rep=$1
sec=$2
shift 2
case "$rep" in 1|2) ;; *) exit 2;; esac
case "$sec" in 5|15|60|120) ;; *) exit 2;; esac
root=${COMPETITION_DIR:-../../../tmp/competition_v1}
mkdir -p "$root/run" "$root/log"
root=$(cd "$root" && pwd)
cp trial.cjs "$root/"
cp ../../docs/map/{highs.js,highs.wasm} cases.json "$root/run/"
image=node:22-alpine@sha256:83d923b3c7447fd998cbada9d918d67f64efc7375a104f4ce681f0e8cd496400
for mode in "$@"; do
 case "$mode" in
  full|quota) cp ../../docs/map/solver_audit.js "$root/run/solver.js";cp ../../docs/map/kernel.wasm "$root/run/";;
  broad) python3 -B wide.py "$root/run/solver.js";cp enhanced.wasm "$root/run/kernel.wasm";;
  lift|focus) python3 -B generate.py "$root/run/solver.js";cp enhanced.wasm "$root/run/kernel.wasm";;
  *) exit 2;;
 esac
 for i in 0 1 2 3 4 5 6 7; do
  if [ -e "$root/log/$mode-$sec-$rep-$i" ]; then
   echo "Refusing to overwrite a run. Set COMPETITION_DIR to a new directory." >&2
   exit 2
  fi
 done
 pids=""
 for i in 0 1 2 3 4 5 6 7; do
  docker run --rm --network none --read-only --cpuset-cpus "$(((i+4*(rep-1))%8))" -v "$root:/data:ro" -w /data "$image" node trial.cjs "$mode" "$i" "$sec" "$rep" > "$root/log/$mode-$sec-$rep-$i" &
  pids="$pids $!"
 done
 status=0
 for pid in $pids; do wait "$pid" || status=1; done
 [ "$status" = 0 ] || exit 1
 echo "$(date -u) finished $mode $sec $rep"
done
