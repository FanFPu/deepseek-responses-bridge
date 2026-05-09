#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

unset PYTHONPATH

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
      PYTHON_BIN="$candidate"
      break
    fi
  done
fi

if [[ ! -d .venv ]]; then
  "$PYTHON_BIN" -m venv .venv
fi

source .venv/bin/activate
PIP_CONFIG_FILE=/dev/null python -m pip install . >/dev/null

set -a
if [[ -f .env ]]; then
  source .env
fi
set +a

exec uvicorn deepseek_responses_bridge.app:app \
  --host "${BRIDGE_HOST:-127.0.0.1}" \
  --port "${BRIDGE_PORT:-8787}"
