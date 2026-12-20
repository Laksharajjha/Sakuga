#!/usr/bin/env bash
# One-command dev startup: FastAPI backend (:8000) + Vite frontend (:5173)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ ! -d "$ROOT/backend/.venv" ]; then
  echo "▸ Creating Python venv…"
  python3 -m venv "$ROOT/backend/.venv"
  "$ROOT/backend/.venv/bin/pip" install -q -r "$ROOT/backend/requirements.txt"
fi
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "▸ Installing frontend deps…"
  (cd "$ROOT/frontend" && npm install --no-audit --no-fund)
fi

cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "▸ Backend  http://127.0.0.1:8000"
(cd "$ROOT/backend" && .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload) &
echo "▸ Studio   http://localhost:5173"
(cd "$ROOT/frontend" && npm run dev -- --host 127.0.0.1) &
wait
