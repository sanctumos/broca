"""Client for Broca SEP control plane (Unix socket or HTTP)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def default_socket_path() -> Path:
    raw = (os.environ.get("BROCA_SEP_SOCKET") or "").strip()
    if raw:
        return Path(raw)
    # Prefer Broca cwd run/; allow override via BROCA_ROOT
    root = (os.environ.get("BROCA_ROOT") or "").strip()
    if root:
        return Path(root) / "run" / "sep.sock"
    return Path("run") / "sep.sock"


def sep_http_url() -> str | None:
    """Cross-host: BROCA_SEP_URL e.g. http://127.0.0.1:8899"""
    raw = (os.environ.get("BROCA_SEP_URL") or "").strip().rstrip("/")
    return raw or None


async def sep_call(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = {"method": method, "params": params or {}}
    http = sep_http_url()
    if http:
        return await asyncio.to_thread(_http_call, http, payload)
    return await _unix_call(payload)


def _http_call(base: str, payload: dict[str, Any]) -> dict[str, Any]:
    url = base + "/v1/sep"
    data = json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"ok": False, "error": f"HTTP {exc.code}: {body}"}
    except URLError as exc:
        return {"ok": False, "error": f"SEP HTTP unreachable: {exc}"}


async def _unix_call(payload: dict[str, Any]) -> dict[str, Any]:
    path = default_socket_path()
    if not path.exists():
        return {
            "ok": False,
            "error": (
                f"SEP socket not found at {path}. "
                "Is Broca running with BROCA_SEP_ENABLED=1?"
            ),
        }
    try:
        reader, writer = await asyncio.open_unix_connection(str(path))
    except OSError as exc:
        return {"ok": False, "error": f"SEP socket connect failed: {exc}"}
    try:
        writer.write((json.dumps(payload) + "\n").encode("utf-8"))
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=60)
        if not line:
            return {"ok": False, "error": "SEP socket closed with no response"}
        return json.loads(line.decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
