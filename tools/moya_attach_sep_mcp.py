#!/usr/bin/env python3
"""Register Broca SEP stdio MCP on Letta and attach lookup_users + broca_send.

Run on moya (or with tunnel to Letta). Requires LETTA_API_KEY / AGENT_API_KEY.

Env:
  LETTA_BASE / LETTA_BASE_URL   default http://127.0.0.1:8284
  LETTA_API_KEY / AGENT_API_KEY required
  SEP_AGENT_ID                 Letta agent to attach (required)
  SEP_MCP_SERVER_NAME          default broca-sep
  SEP_MCP_RUN_SCRIPT           path to run-sep-mcp-stdio.sh for that Broca
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

LETTA_BASE = (
    os.getenv("LETTA_BASE")
    or os.getenv("LETTA_BASE_URL")
    or "http://127.0.0.1:8284"
).rstrip("/")
AGENT_ID = os.getenv("SEP_AGENT_ID", "").strip()
SERVER_NAME = os.getenv("SEP_MCP_SERVER_NAME", "broca-sep").strip()
RUN_SCRIPT = os.getenv("SEP_MCP_RUN_SCRIPT", "").strip()
TOOL_NAMES = frozenset({"lookup_users", "broca_send"})


def _api_key() -> str:
    for k in ("LETTA_API_KEY", "AGENT_API_KEY", "LETTA_SERVER_PASSWORD"):
        v = os.environ.get(k, "").strip()
        if v:
            return v
    return ""


def req(method: str, path: str, body: dict | None = None):
    key = _api_key()
    data = None if body is None else json.dumps(body).encode()
    if method.upper() in ("POST", "PATCH", "PUT") and data is None:
        data = b"{}"
    r = urllib.request.Request(
        LETTA_BASE + path,
        data=data,
        method=method.upper(),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            raw = resp.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        print(e.read().decode()[:2000], file=sys.stderr)
        raise


def tool_list(payload):
    if isinstance(payload, list):
        return payload
    return payload.get("tools") or payload.get("data") or []


def main() -> int:
    if not _api_key():
        print("LETTA_API_KEY (or AGENT_API_KEY) required", file=sys.stderr)
        return 2
    if not AGENT_ID:
        print("SEP_AGENT_ID required", file=sys.stderr)
        return 2
    if not RUN_SCRIPT:
        print("SEP_MCP_RUN_SCRIPT required", file=sys.stderr)
        return 2

    existing = req("GET", "/v1/mcp-servers/")
    servers = existing if isinstance(existing, list) else existing.get("mcp_servers", [])
    server_id = None
    for s in servers or []:
        if (s.get("server_name") or s.get("name")) == SERVER_NAME:
            server_id = s.get("id")
            print("reuse mcp server", server_id)
            break

    if not server_id:
        created = req(
            "POST",
            "/v1/mcp-servers/",
            {
                "server_name": SERVER_NAME,
                "config": {
                    "mcp_server_type": "stdio",
                    "command": RUN_SCRIPT,
                    "args": [],
                    "env": None,
                },
            },
        )
        server_id = created.get("id") or (created.get("mcp_server") or {}).get("id")
        print("created mcp server", server_id)

    if not server_id:
        print("no server id", file=sys.stderr)
        return 1

    # Discover tools: GET connect + PATCH refresh + POST resync (best-effort)
    for method, path, label in (
        ("GET", f"/v1/mcp-servers/connect/{server_id}", "connect"),
        ("PATCH", f"/v1/mcp-servers/{server_id}/refresh", "refresh"),
        ("POST", f"/v1/tools/mcp/servers/{SERVER_NAME}/resync", "resync"),
    ):
        try:
            req(method, path)
            print(label, "ok")
        except Exception as exc:
            print(label, "skip/fail", exc)

    # Prefer trailing slash (Rico pattern)
    tools = []
    for path in (
        f"/v1/mcp-servers/{server_id}/tools/",
        f"/v1/mcp-servers/{server_id}/tools",
        f"/v1/tools/mcp/servers/{SERVER_NAME}/tools",
    ):
        try:
            tools = tool_list(req("GET", path))
            if tools:
                print("tools from", path, len(tools))
                break
        except Exception as exc:
            print("list", path, "fail", exc)

    attach_ids = []
    for t in tools:
        name = t.get("name") or ""
        if name in TOOL_NAMES or name.endswith("lookup_users") or name.endswith(
            "broca_send"
        ):
            tid = t.get("id")
            if tid:
                attach_ids.append(tid)
                print("tool", name, tid)

    if not attach_ids:
        print("No SEP tools discovered to attach", file=sys.stderr)
        return 1

    agent = req("GET", f"/v1/agents/{AGENT_ID}")
    tools_on_agent = agent.get("tools") or []
    current = {t.get("id") for t in tools_on_agent if t.get("id")}

    # Detach legacy MCP tool named send_message (Letta reserved) if still attached.
    for t in tools_on_agent:
        name = (t.get("name") or "").strip()
        tid = t.get("id")
        if not tid:
            continue
        bare = name.split("__")[-1] if "__" in name else name
        if bare == "send_message" or name.endswith("send_message"):
            try:
                req("PATCH", f"/v1/agents/{AGENT_ID}/tools/detach/{tid}")
                print("detached legacy", name, tid)
                current.discard(tid)
            except Exception as exc:
                print("detach fail", name, tid, exc)

    for tid in attach_ids:
        if tid in current:
            print("already attached", tid)
            continue
        req("PATCH", f"/v1/agents/{AGENT_ID}/tools/attach/{tid}")
        print("attached", tid)

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
