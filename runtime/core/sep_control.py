"""SEP control plane — Unix socket (default) + optional HTTP for cross-host.

Broca process owns the live PluginManager. Stdio MCP (separate process) talks
here over the Unix socket so Letta needs no extra TCP port by default.

Env:
  BROCA_SEP_ENABLED=1          — start control plane with Broca
  BROCA_SEP_SOCKET=path        — Unix socket path (default: run/sep.sock)
  BROCA_SEP_HTTP_LISTEN=host:port — optional TCP JSON API (cross-host / HTTP MCP)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from aiohttp import web

from runtime.core.sep_service import SepService, get_sep_service

logger = logging.getLogger(__name__)


def default_socket_path() -> Path:
    raw = (os.environ.get("BROCA_SEP_SOCKET") or "").strip()
    if raw:
        return Path(raw)
    return Path("run") / "sep.sock"


def sep_enabled() -> bool:
    return (os.environ.get("BROCA_SEP_ENABLED") or "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


async def handle_sep_request(payload: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a SEP JSON request to the in-process SepService."""
    service = get_sep_service()
    if service is None:
        return {"ok": False, "error": "SEP service not ready"}

    method = (payload.get("method") or "").strip()
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    if method == "lookup_users":
        return await service.lookup_users(
            query=params.get("query"),
            limit=int(params.get("limit") or 50),
        )
    if method == "send_message":
        profile_id = params.get("profile_id")
        return await service.send_message(
            text=str(params.get("text") or ""),
            profile_id=int(profile_id) if profile_id is not None else None,
            platform=params.get("platform"),
            platform_user_id=(
                str(params["platform_user_id"])
                if params.get("platform_user_id") is not None
                else None
            ),
        )
    if method == "health":
        return {
            "ok": True,
            "sendable_platforms": service.sendable_platforms(),
        }
    return {"ok": False, "error": f"unknown method: {method}"}


class SepControlServer:
    """Unix socket line-protocol + optional aiohttp TCP."""

    def __init__(self, service: SepService):
        self.service = service
        self._unix_server: asyncio.AbstractServer | None = None
        self._http_runner: web.AppRunner | None = None

    async def start(self) -> None:
        sock_path = default_socket_path()
        sock_path.parent.mkdir(parents=True, exist_ok=True)
        if sock_path.exists():
            try:
                sock_path.unlink()
            except OSError:
                pass

        self._unix_server = await asyncio.start_unix_server(
            self._handle_unix_client, path=str(sock_path)
        )
        try:
            os.chmod(sock_path, 0o600)
        except OSError:
            pass
        logger.info("SEP control listening on unix:%s", sock_path)

        listen = (os.environ.get("BROCA_SEP_HTTP_LISTEN") or "").strip()
        if listen:
            await self._start_http(listen)

    async def _start_http(self, listen: str) -> None:
        if ":" in listen:
            host, _, port_s = listen.rpartition(":")
            host = host.strip() or "127.0.0.1"
            port = int(port_s)
        else:
            host, port = "127.0.0.1", int(listen)

        app = web.Application()
        app.router.add_get("/health", self._http_health)
        app.router.add_post("/v1/sep", self._http_sep)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host, port)
        await site.start()
        self._http_runner = runner
        logger.info("SEP HTTP listening on http://%s:%s", host, port)

    async def stop(self) -> None:
        if self._unix_server is not None:
            self._unix_server.close()
            await self._unix_server.wait_closed()
            self._unix_server = None
        if self._http_runner is not None:
            await self._http_runner.cleanup()
            self._http_runner = None
        sock_path = default_socket_path()
        if sock_path.exists():
            try:
                sock_path.unlink()
            except OSError:
                pass

    async def _handle_unix_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            while not reader.at_eof():
                line = await reader.readline()
                if not line:
                    break
                try:
                    payload = json.loads(line.decode("utf-8"))
                except json.JSONDecodeError:
                    resp = {"ok": False, "error": "invalid json"}
                else:
                    if not isinstance(payload, dict):
                        resp = {"ok": False, "error": "payload must be object"}
                    else:
                        resp = await handle_sep_request(payload)
                writer.write((json.dumps(resp) + "\n").encode("utf-8"))
                await writer.drain()
        except Exception as exc:
            logger.exception("SEP unix client error: %s", exc)
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def _http_health(self, _request: web.Request) -> web.Response:
        body = await handle_sep_request({"method": "health"})
        return web.json_response(body)

    async def _http_sep(self, request: web.Request) -> web.Response:
        try:
            payload = await request.json()
        except Exception:
            return web.json_response(
                {"ok": False, "error": "invalid json"}, status=400
            )
        if not isinstance(payload, dict):
            return web.json_response(
                {"ok": False, "error": "payload must be object"}, status=400
            )
        body = await handle_sep_request(payload)
        status = 200 if body.get("ok") else 400
        return web.json_response(body, status=status)
