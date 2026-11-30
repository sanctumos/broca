#!/usr/bin/env python3
"""Unwrap legacy human_core JSON from Letta human blocks (plain prose only).

Usage (on a host with Letta API access)::

  LETTA_BASE=http://127.0.0.1:8284 \\
  LETTA_API_KEY=… \\
  python3 tools/repair_human_core_blocks.py [--dry-run]

Paginate GET /v1/blocks/?label=human and PATCH any value that is the old
``{"type":"human_core",...}`` envelope to ``data.content`` only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common.human_block import is_legacy_human_core_json, unwrap_human_block_value


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _request(
    method: str,
    url: str,
    *,
    key: str,
    body: dict | None = None,
) -> tuple[int, object]:
    data = None
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            status = int(getattr(resp, "status", 200) or 200)
            if not raw:
                return status, None
            try:
                return status, json.loads(raw)
            except json.JSONDecodeError:
                return status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed: object = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = raw
        return int(exc.code), parsed


def iter_human_blocks(base: str, key: str, page_size: int = 100):
    after = None
    while True:
        q = {"label": "human", "limit": str(page_size), "order": "asc"}
        if after:
            q["after"] = after
        url = base.rstrip("/") + "/v1/blocks/?" + urllib.parse.urlencode(q)
        status, body = _request("GET", url, key=key)
        if status != 200:
            raise RuntimeError(f"list blocks failed HTTP {status}: {body!r}")
        rows = body if isinstance(body, list) else (body or {}).get("data") or []
        if not rows:
            return
        for row in rows:
            yield row
        if len(rows) < page_size:
            return
        last = rows[-1]
        after = last.get("id") if isinstance(last, dict) else getattr(last, "id", None)
        if not after:
            return


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="Report only; do not PATCH")
    ap.add_argument(
        "--base",
        default=_env("LETTA_BASE") or _env("LETTA_BASE_URL") or "http://127.0.0.1:8284",
    )
    ap.add_argument(
        "--api-key",
        default=_env("LETTA_API_KEY")
        or _env("LETTA_SERVER_PASSWORD")
        or _env("AGENT_API_KEY"),
    )
    args = ap.parse_args()
    if not args.api_key:
        print("LETTA_API_KEY / LETTA_SERVER_PASSWORD required", file=sys.stderr)
        return 2

    scanned = 0
    repaired = 0
    skipped = 0
    errors = 0

    for row in iter_human_blocks(args.base, args.api_key):
        if not isinstance(row, dict):
            continue
        scanned += 1
        bid = row.get("id")
        value = row.get("value")
        if not bid or not is_legacy_human_core_json(value):
            skipped += 1
            continue
        plain = unwrap_human_block_value(value)
        label = row.get("label") or "human"
        name = row.get("name") or ""
        preview = plain.replace("\n", " \\n ")[:120]
        print(f"REPAIR {bid} label={label} name={name!r} → {preview!r}")
        if args.dry_run:
            repaired += 1
            continue
        status, body = _request(
            "PATCH",
            args.base.rstrip("/") + "/v1/blocks/" + urllib.parse.quote(str(bid), safe=""),
            key=args.api_key,
            body={"value": plain},
        )
        if status not in (200, 201):
            errors += 1
            print(f"  FAIL HTTP {status}: {body!r}", file=sys.stderr)
            continue
        repaired += 1

    print(
        f"Done scanned={scanned} repaired={repaired} "
        f"already_plain_or_other={skipped} errors={errors} "
        f"dry_run={args.dry_run}"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
