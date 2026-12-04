# SEP — Broca lookup + mid-turn send

Optional tools so a Letta agent can look up Broca users and message them on a
chosen channel **during** another user's turn (chain of engagement).

## Where it lives

**Broca runtime — not SMCP.** Logic uses this Broca's DB and plugin send
handlers. Letta attaches an optional MCP that talks to Broca's SEP control
plane.

## Enable on a Broca

```bash
# in that agent's broca/.env
BROCA_SEP_ENABLED=1
# optional:
# BROCA_SEP_SOCKET=/absolute/path/run/sep.sock
# BROCA_SEP_HTTP_LISTEN=127.0.0.1:8899   # cross-host / HTTP clients
```

Restart Broca. It listens on a **Unix socket** (`run/sep.sock` by default) —
no extra TCP port unless you set `BROCA_SEP_HTTP_LISTEN`.

## Attach MCP to Letta (stdio, default)

Command (cwd = that Broca tree, same venv Broca uses):

```text
/path/to/sanctum/venv/bin/python -m runtime.sep_mcp
```

Env for the MCP process:

| Var | Purpose |
|-----|---------|
| `BROCA_SEP_SOCKET` | Unix socket Broca opened (default `run/sep.sock` relative to Broca cwd) |
| `BROCA_ROOT` | Broca tree root if cwd differs |
| `BROCA_SEP_URL` | If set (e.g. `http://host:8899`), MCP uses HTTP `/v1/sep` instead of the socket |

## Tools

1. **`lookup_users`** — `query`, `limit` → users + **sendable** channels only
   (platforms with a registered plugin send handler).
2. **`broca_send`** — `text` + `profile_id` **or** `platform` + `platform_user_id`.
   Delivers now, writes a Broca transcript row, does not swap human blocks.
   Named `broca_send` on purpose: Letta reserves `send_message` for its assistant mouth.

## Channels

A platform is a SEP channel iff its plugin registered a message/send handler
(`get_message_handler`). If there is no send handler, it is not listed and
cannot be targeted.
