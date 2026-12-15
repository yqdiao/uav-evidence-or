#!/bin/zsh
cd "$(dirname "$0")"
if curl -fsS http://127.0.0.1:8765/meta | grep -q 'pre_candidates'; then
  open http://127.0.0.1:8765
else
  if [[ -x .venv/bin/python ]]; then
    .venv/bin/python -B studio/server.py --open
  else
    python3 -B studio/server.py --open
  fi
fi
