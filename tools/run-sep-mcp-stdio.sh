#!/usr/bin/env bash
# Letta stdio MCP entry for Broca SEP tools.
# Usage: place next to a Broca tree (or set BROCA_ROOT) and point Letta MCP
# stdio config at this script.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export BROCA_ROOT="${BROCA_ROOT:-$ROOT}"
export BROCA_SEP_SOCKET="${BROCA_SEP_SOCKET:-$BROCA_ROOT/run/sep.sock}"
cd "$BROCA_ROOT"
# Prefer Broca's venv when present (moya: /home/rizzn/sanctum/venv)
if [[ -n "${BROCA_PYTHON:-}" ]]; then
  exec "$BROCA_PYTHON" -m runtime.sep_mcp
fi
if [[ -x /home/rizzn/sanctum/venv/bin/python ]]; then
  exec /home/rizzn/sanctum/venv/bin/python -m runtime.sep_mcp
fi
exec python3 -m runtime.sep_mcp
