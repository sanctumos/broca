"""SEP MCP stdio server — official mcp SDK (SMCP-compatible for Letta).

Tools: lookup_users, broca_send. Talks to Broca SEP control over Unix socket
(or BROCA_SEP_URL HTTP).

``broca_send`` is intentional — Letta treats the name ``send_message`` as its
designated assistant-message mouth (kwarg ``message``). Broca SEP uses ``text``
+ platform addressing, so sharing that name 400s Letta history listing.

Supports mcp 1.x list_tools/call_tool decorators and mcp 2.x add_request_handler
(same bind pattern as sanctum smcp).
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
from mcp.types import CallToolResult, TextContent, Tool

from runtime.sep_mcp.client import sep_call

SERVER_NAME = "broca-sep"
SERVER_VERSION = "0.1.0"

TOOLS = [
    Tool(
        name="lookup_users",
        description=(
            "Search users known to this Broca instance. Returns people and their "
            "sendable channels (platforms with a send handler). Use before "
            "broca_send when you need a profile_id or platform + platform_user_id."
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
        name="broca_send",
        description=(
            "Send a message to a Broca user on a chosen channel mid-turn "
            "(SEP). Does not end the current speaker's turn. Provide "
            "profile_id OR platform + platform_user_id, plus text. "
            "Not Letta's send_message — that name is reserved for Letta's "
            "assistant mouth."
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


def _tool_text_result(text: str, *, is_error: bool = False) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        isError=is_error,
    )


def bind_mcp_tool_handlers(server: Server, list_tools_handler, call_tool_handler) -> None:
    """mcp 1.x decorators or mcp 2.x request handlers (SMCP issue #57)."""
    list_reg = getattr(server, "list_tools", None)
    call_reg = getattr(server, "call_tool", None)
    if callable(list_reg) and callable(call_reg):
        list_reg()(list_tools_handler)
        call_reg()(call_tool_handler)
        return

    add_handler = getattr(server, "add_request_handler", None)
    if not callable(add_handler):
        raise RuntimeError(
            "MCP Server exposes neither list_tools/call_tool nor add_request_handler"
        )

    from mcp.types import CallToolRequestParams, ListToolsResult, PaginatedRequestParams

    async def on_list_tools(_ctx, _params):
        tools = await list_tools_handler()
        if isinstance(tools, ListToolsResult):
            return tools
        return ListToolsResult(tools=list(tools))

    async def on_call_tool(_ctx, params: CallToolRequestParams):
        arguments = params.arguments or {}
        if not isinstance(arguments, dict):
            arguments = dict(arguments)
        return await call_tool_handler(params.name, arguments)

    add_handler("tools/list", PaginatedRequestParams, on_list_tools)
    add_handler("tools/call", CallToolRequestParams, on_call_tool)


def create_server() -> Server:
    try:
        server = Server(name=SERVER_NAME, version=SERVER_VERSION)
    except TypeError:
        server = Server(SERVER_NAME)

    async def list_tools_handler():
        return TOOLS

    async def call_tool_handler(tool_name: str, arguments: dict[str, Any]):
        args = arguments or {}
        if tool_name == "lookup_users":
            result = await sep_call(
                "lookup_users",
                {
                    "query": args.get("query"),
                    "limit": args.get("limit", 50),
                },
            )
        elif tool_name in ("broca_send", "send_message"):
            # send_message kept as call alias during cutover; MCP advertises broca_send only.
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
            result = {"ok": False, "error": f"unknown tool: {tool_name}"}

        text = json.dumps(result, indent=2, ensure_ascii=False)
        is_error = not result.get("ok", True)
        return _tool_text_result(text, is_error=is_error)

    bind_mcp_tool_handlers(server, list_tools_handler, call_tool_handler)
    return server


async def run_stdio() -> None:
    """Main stdio MCP loop (Letta-compatible)."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.StreamHandler) and getattr(
            handler, "stream", None
        ) is sys.stdout:
            root.removeHandler(handler)

    server = create_server()
    async with stdio_server() as (read_stream, write_stream):
        init_opts = None
        create_init = getattr(server, "create_initialization_options", None)
        if callable(create_init):
            try:
                init_opts = create_init()
            except TypeError:
                init_opts = None
        if init_opts is None:
            init_opts = InitializationOptions(
                server_name=SERVER_NAME,
                server_version=SERVER_VERSION,
                capabilities=server.get_capabilities(
                    notification_options=NotificationOptions(),
                    experimental_capabilities={},
                ),
            )
        await server.run(read_stream, write_stream, init_opts)


def main() -> None:
    try:
        asyncio.run(run_stdio())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        logger.error("SEP MCP server error: %s", exc, exc_info=True)
        sys.exit(1)
