"""SEP MCP stdio server — official mcp SDK (same pattern as SMCP for Letta).

Tools: lookup_users, send_message. Talks to Broca SEP control over Unix socket
(or BROCA_SEP_URL HTTP).
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

# WARNING+ to stderr only — stdout is JSON-RPC
logging.basicConfig(
    level=logging.WARNING,
    format="%(levelname)s: %(message)s",
    stream=sys.stderr,
    force=True,
)
logger = logging.getLogger("broca-sep-mcp")

from mcp.server import NotificationOptions, Server
from mcp.server.models import InitializationOptions
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from runtime.sep_mcp.client import sep_call

SERVER_NAME = "broca-sep"
SERVER_VERSION = "0.1.0"

TOOLS = [
    Tool(
        name="lookup_users",
        description=(
            "Search users known to this Broca instance. Returns people and their "
            "sendable channels (platforms with a send handler). Use before "
            "send_message when you need a profile_id or platform + platform_user_id."
        ),
        inputSchema={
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
    ),
    Tool(
        name="send_message",
        description=(
            "Send a message to a Broca user on a chosen channel mid-turn "
            "(SEP). Does not end the current speaker's turn. Provide "
            "profile_id OR platform + platform_user_id, plus text."
        ),
        inputSchema={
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
    ),
]


def create_server() -> Server:
    server = Server(SERVER_NAME)

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return TOOLS

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any] | None):
        args = arguments or {}
        if name == "lookup_users":
            result = await sep_call(
                "lookup_users",
                {
                    "query": args.get("query"),
                    "limit": args.get("limit", 50),
                },
            )
        elif name == "send_message":
            result = await sep_call(
                "send_message",
                {
                    "text": args.get("text"),
                    "profile_id": args.get("profile_id"),
                    "platform": args.get("platform"),
                    "platform_user_id": args.get("platform_user_id"),
                },
            )
        else:
            result = {"ok": False, "error": f"unknown tool: {name}"}

        text = json.dumps(result, indent=2, ensure_ascii=False)
        # MCP call_tool returns list of content blocks
        return [TextContent(type="text", text=text)]

    return server


async def run_stdio() -> None:
    """Main stdio MCP loop (Letta-compatible)."""
    # Quiet any handlers that might touch stdout
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.StreamHandler) and getattr(
            handler, "stream", None
        ) is sys.stdout:
            root.removeHandler(handler)

    server = create_server()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            InitializationOptions(
                server_name=SERVER_NAME,
                server_version=SERVER_VERSION,
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            ),
        )


def main() -> None:
    try:
        asyncio.run(run_stdio())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        logger.error("SEP MCP server error: %s", exc, exc_info=True)
        sys.exit(1)
