#!/usr/bin/env python3
"""Surgically rename Broca SEP tool_calls send_message -> broca_send in Letta PG.

Only rewrite rows where tool_calls contain function.name == send_message AND the
function arguments JSON includes a "text" key (Broca SEP shape). Leave Letta-native
send_message(message=...) untouched.

Run on the Letta host (talyn): sudo access to `psql -d letta`.

  DRY_RUN=1 python3 tools/migrate_broca_send_history.py
  python3 tools/migrate_broca_send_history.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

BACKUP_TABLE = "messages_bak_broca_send_rename_" + datetime.now(timezone.utc).strftime(
    "%Y%m%d%H%M%S"
)
DRY_RUN = os.environ.get("DRY_RUN", "0") == "1"


def psql(sql: str, *, tuples: bool = True) -> str:
    cmd = ["sudo", "-u", "postgres", "psql", "-d", "letta", "-v", "ON_ERROR_STOP=1"]
    if tuples:
        cmd += ["-t", "-A"]
    cmd += ["-c", sql]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout or f"psql exit {r.returncode}")
    return r.stdout


def is_broca_shaped(fn: dict) -> bool:
    if (fn.get("name") or "") != "send_message":
        return False
    raw = fn.get("arguments")
    if raw is None:
        return False
    if isinstance(raw, dict):
        args = raw
    else:
        try:
            args = json.loads(raw) if isinstance(raw, str) else {}
        except Exception:
            return False
    if not isinstance(args, dict):
        return False
    if "text" in args and "message" not in args:
        return True
    if "text" in args and ("platform" in args or "profile_id" in args):
        return True
    return False


def rewrite_tool_calls(raw) -> tuple[object, int]:
    if raw is None:
        return raw, 0
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except Exception:
            return raw, 0
    else:
        data = raw
    if not isinstance(data, list):
        return raw, 0
    n = 0
    for tc in data:
        if not isinstance(tc, dict):
            continue
        fn = tc.get("function")
        if isinstance(fn, dict) and is_broca_shaped(fn):
            fn["name"] = "broca_send"
            n += 1
        if (tc.get("name") or "") == "send_message":
            args_raw = tc.get("arguments")
            try:
                args = (
                    args_raw
                    if isinstance(args_raw, dict)
                    else json.loads(args_raw or "{}")
                )
            except Exception:
                args = {}
            if isinstance(args, dict) and "text" in args and "message" not in args:
                tc["name"] = "broca_send"
                n += 1
    return data, n


def main() -> int:
    print("scanning messages.tool_calls for Broca-shaped send_message…")
    out = psql(
        "SELECT id::text FROM messages "
        "WHERE tool_calls IS NOT NULL "
        "AND tool_calls::text LIKE '%send_message%' "
        "AND tool_calls::text LIKE '%text%'"
    )
    ids = [line.strip() for line in out.splitlines() if line.strip()]
    print(f"candidates: {len(ids)}")

    updates: list[tuple[str, str]] = []
    total_renames = 0
    for mid in ids:
        row = psql(f"SELECT tool_calls::text FROM messages WHERE id = '{mid}'")
        raw = row.rstrip("\n")
        if not raw:
            continue
        try:
            parsed = json.loads(raw)
        except Exception as e:
            print("skip bad json", mid, e)
            continue
        new_data, n = rewrite_tool_calls(parsed)
        if n == 0:
            continue
        total_renames += n
        updates.append((mid, json.dumps(new_data, ensure_ascii=False)))

    print(f"rows to update: {len(updates)}; tool_call renames: {total_renames}")
    if DRY_RUN:
        print("DRY_RUN=1 — no writes")
        for mid, _ in updates[:5]:
            print(" would update", mid)
        return 0

    if not updates:
        print("nothing to do")
        return 0

    id_list = ",".join(f"'{i}'" for i, _ in updates)
    psql(
        f"CREATE TABLE {BACKUP_TABLE} AS "
        f"SELECT * FROM messages WHERE id IN ({id_list})",
        tuples=False,
    )
    print("backup table", BACKUP_TABLE)

    for mid, payload in updates:
        tag = "j" + mid.replace("-", "")[-12:]
        sql = (
            f"UPDATE messages SET tool_calls = ${tag}${payload}${tag}$::json "
            f"WHERE id = '{mid}'"
        )
        psql(sql, tuples=False)

    residual = psql(
        "SELECT count(*) FROM messages "
        "WHERE tool_calls::text LIKE '%\"name\": \"send_message\"%' "
        "AND tool_calls::text LIKE '%\"text\"%'"
    ).strip()
    print("residual candidate-pattern count:", residual)
    print("done")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print("FATAL:", e, file=sys.stderr)
        raise SystemExit(1)
