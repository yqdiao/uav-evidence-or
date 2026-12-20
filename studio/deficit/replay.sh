#!/bin/bash
set -eu
cd "$(dirname "$0")"
out=$(mktemp -d)
shasum -a 256 -c inputs.sha256
cmp cases.json ../../docs/map/deficit.json
cmp kernel.wasm ../../docs/map/deficit.wasm
python3 -B - <<'PY'
import runpy
from pathlib import Path
assert runpy.run_path('generate.py')['s']==Path('../../docs/map/deficit_solver.js').read_text()
PY
node start.cjs
node bounds.cjs
python3 -B rebuild_inputs.py
python3 -B audit.py records.jsonl.gz --screen
python3 -B report.py records.jsonl.gz --preview "$out"
for table in RESULTS.md summary.csv pairs.csv matched.csv endpoints.csv envelope.csv; do
 cmp "$out/$table" "$table"
done
for web in deficit-results.html deficit-routes.json; do
 cmp "$out/$web" "../../docs/map/$web"
done
node ../check_replay.cjs
node ../check_certificate.cjs ../example_export.json > "$out/legacy.txt"
if [ "${SKIP_FRONTIER:-0}" != 1 ]; then
 node frontier.cjs "$out"
 python3 -B frontier_report.py "$out"
 cmp "$out/FRONTIER.md" FRONTIER.md
 cmp "$out/frontier.csv" frontier.csv
 python3 -B - "$out" <<'PY'
import gzip,sys,json
with gzip.open(sys.argv[1]+'/frontier.json.gz') as a,gzip.open('frontier.json.gz') as b:
    assert json.load(a)==json.load(b)
PY
fi
echo "Verified solution and report archives. Replay directory $out"
