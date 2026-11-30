"""Run: python -m runtime.sep_mcp

Letta MCP attach (stdio): command = broca venv python, args = -m runtime.sep_mcp,
cwd = that Broca tree, env includes BROCA_SEP_SOCKET or BROCA_SEP_URL.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure Broca root is on sys.path when launched as -m from another cwd
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def main() -> None:
    from runtime.sep_mcp.server import run_stdio

    asyncio.run(run_stdio())


if __name__ == "__main__":
    main()
