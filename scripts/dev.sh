#!/usr/bin/env bash
# Launch the FastAPI gateway (backend) and the Next.js portal (frontend)
# together for local development.
#
# Usage:
#   ./scripts/dev.sh                  # default ports: 8000 backend, 3000 frontend
#   BACKEND_PORT=9000 ./scripts/dev.sh
#   ./scripts/dev.sh backend          # backend only
#   ./scripts/dev.sh frontend         # frontend only
#
# Both processes are foregrounded and share this script's stdout. Ctrl-C
# tears down both cleanly — the trap below forwards SIGINT/SIGTERM to
# every child in the process group.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"
MODE="${1:-all}"

# Resolve the Python interpreter: prefer an active venv, fall back to python3.
if [[ -n "${VIRTUAL_ENV:-}" ]]; then
    PY="$VIRTUAL_ENV/bin/python"
elif [[ -x ".venv/bin/python" ]]; then
    PY=".venv/bin/python"
else
    PY="$(command -v python3 || command -v python)"
fi

if [[ -z "${PY:-}" ]]; then
    echo "error: no python interpreter found on PATH" >&2
    exit 1
fi

PIDS=()

cleanup() {
    trap - INT TERM EXIT
    if [[ ${#PIDS[@]} -gt 0 ]]; then
        echo
        echo "[dev.sh] stopping ${#PIDS[@]} child process(es)..."
        kill "${PIDS[@]}" 2>/dev/null || true
        wait "${PIDS[@]}" 2>/dev/null || true
    fi
}
trap cleanup INT TERM EXIT

start_backend() {
    echo "[dev.sh] starting gateway on :$BACKEND_PORT (python=$PY)"
    "$PY" -m uvicorn gateway.app:app \
        --reload \
        --host 0.0.0.0 \
        --port "$BACKEND_PORT" &
    PIDS+=($!)
}

start_frontend() {
    if [[ ! -d "portal/node_modules" ]]; then
        echo "[dev.sh] installing portal dependencies (first run)..."
        (cd portal && npm install)
    fi
    echo "[dev.sh] starting portal on :$FRONTEND_PORT"
    (cd portal && npm run dev -- --port "$FRONTEND_PORT") &
    PIDS+=($!)
}

case "$MODE" in
    all)
        start_backend
        start_frontend
        ;;
    backend)
        start_backend
        ;;
    frontend)
        start_frontend
        ;;
    *)
        echo "usage: $0 [all|backend|frontend]" >&2
        exit 2
        ;;
esac

echo "[dev.sh] ready. ctrl-c to stop."
wait
