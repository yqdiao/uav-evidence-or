#!/bin/zsh
cd "$(dirname "$0")" || exit 1
if curl -fsS http://127.0.0.1:8776/fleet | grep -q 'mission.js'; then
  open http://127.0.0.1:8776/fleet
elif [[ -x .venv/bin/python ]]; then
  .venv/bin/python -B studio/server.py --port 8776 --map
else
  python3 -B studio/server.py --port 8776 --map
fi
