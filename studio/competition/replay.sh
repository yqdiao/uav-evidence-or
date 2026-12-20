#!/bin/bash
# No paid services. Python standard library checks, optional network regeneration with NumPy.
set -eu
cd "$(dirname "$0")"
scratch=$(mktemp -d)
python3 -B report.py --archive --out "$scratch" > "$scratch/log"
cmp "$scratch/RESULTS.md" RESULTS.md
python3 -B audit.py records.jsonl.gz
python3 -B audit.py transfer.jsonl.gz
python3 -B reprice.py transfer.jsonl.gz "$scratch"
cmp "$scratch/TRANSFER.md" TRANSFER.md
python3 -B policy.py --out "$scratch/POLICY.md" > "$scratch/log"
cmp "$scratch/POLICY.md" POLICY.md
cp records.jsonl.gz "$scratch"
python3 -B effects.py "$scratch"
python3 -B deadline.py "$scratch"
python3 -B visual.py "$scratch"
for f in EFFECTS.md DEADLINE.md explorer.html endpoints.csv; do cmp "$scratch/$f" "$f"; done
python3 -B ../competition_example.py > "$scratch/log"
python3 -B generate.py "$scratch/solver.js"
node check.cjs "$scratch/solver.js"
if [ "${SKIP_REPRICE:-0}" != 1 ]; then node verify_price.cjs; fi
if python3 -c "import numpy" 2>/dev/null; then python3 -B rebuild_inputs.py; fi
echo "Replayed reports and checked both result archives. Rebuilt copies are in $scratch"
