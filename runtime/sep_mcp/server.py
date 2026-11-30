"""Minimal MCP stdio server for SEP tools (no third-party mcp package).

Speaks JSON-RPC 2.0 with Content-Length framing (MCP transport).
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

from runtime.sep_mcp.client import sep_call

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "broca-sep", "version": "0.1.0"}

TOOLS = [
    {
        "name": "lookup_users",
        "description": (
            "Search users known to this Broca instance. Returns people and their "
            "sendable channels (platforms with a send handler). Use before "
            "send_message when you need a profile_id or platform + platform_user_id."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional search (username, display name, id, platform)",
                },
                "limit": {
                    "type": "integer",
                    "description": "Max users to return (default 50)",
                    "default": 50,
                },
            },
        },
    },
    {
        "name": "send_message",
        "description": (
            "Send a message to a Broca user on a chosen channel mid-turn "
            "(SEP). Does not end the current speaker's turn. Provide "
            "profile_id OR platform + platform_user_id, plus text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Message body to send"},
                "profile_id": {
                    "type": "integer",
                    "description": "Broca platform_profiles.id",
                },
                "platform": {
                    "type": "string",
                    "description": "Channel/platform name (e.g. telegram)",
                },
                "platform_user_id": {
                    "type": "string",
                    "description": "Stable id on that platform",
                },
            },
            "required": ["text"],
        },
    },
]


def _read_message(stdin_buffer: Any) -> dict[str, Any] | None:
    """Read one Content-Length framed JSON-RPC message from a binary stdin."""
    headers: dict[str, str] = {}
    while True:
        line = stdin_buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        if b":" in line:
            key, _, val = line.partition(b":")
            headers[key.decode("ascii").strip().lower()] = val.decode("ascii").strip()

    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = stdin_buffer.read(length)
    if not body:
        return None
    return json.loads(body.decode("utf-8"))


def _write_message(payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(
        f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii") + raw
    )
    sys.stdout.buffer.flush()


async def _call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "lookup_users":
        return await sep_call(
            "lookup_users",
            {
                "query": arguments.get("query"),
                "limit": arguments.get("limit", 50),
            },
        )
    if name == "send_message":
        return await sep_call(
            "send_message",
            {
                "text": arguments.get("text"),
                "profile_id": arguments.get("profile_id"),
                "platform": arguments.get("platform"),
                "platform_user_id": arguments.get("platform_user_id"),
            },
        )
    return {"ok": False, "error": f"unknown tool: {name}"}


def _tool_result(result: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(result, indent=2, ensure_ascii=False)
    is_error = not result.get("ok", True)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


async def _dispatch(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications (no id) — ignore
    if msg_id is None and method:
        if method == "notifications/initialized":
            return None
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"tools": TOOLS},
        }

    if method == "tools/call":
        name = params.get("name") or ""
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            arguments = {}
        result = await _call_tool(name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": _tool_result(result),
        }

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


async def run_stdio() -> None:
    """Main stdio MCP loop."""
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    loop = asyncio.get_running_loop()
    stdin = sys.stdin.buffer

    while True:
        msg = await loop.run_in_executor(None, _read_message, stdin)
        if msg is None:
            break
        try:
            response = await _dispatch(msg)
        except Exception as exc:
            logger.exception("SEP MCP dispatch error")
            if "id" in msg:
                response = {
                    "jsonrpc": "2.0",
                    "id": msg.get("id"),
                    "error": {"code": -32603, "message": str(exc)},
                }
            else:
                response = None
        if response is not None:
            _write_message(response)
