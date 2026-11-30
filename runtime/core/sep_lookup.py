"""SEP user lookup — Broca users + sendable channels only."""

from __future__ import annotations

from typing import Any

from database.operations.users import list_platform_profiles


async def lookup_users(
    *,
    sendable_platforms: set[str] | list[str],
    query: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Search Broca platform profiles, grouped by letta_user_id.

    Only channels whose platform is in ``sendable_platforms`` (plugin has a
    registered send / message handler) are included. Users with no sendable
    channel are omitted.

    ``query`` matches username, display_name, platform_user_id, platform, or
    letta_user_id / profile id (substring, case-insensitive). Empty query
    returns recent profiles (up to limit users).
    """
    platforms = {str(p) for p in sendable_platforms if p}
    if not platforms:
        return []

    rows = await list_platform_profiles()
    q = (query or "").strip().lower()
    limit = max(1, min(int(limit or 50), 200))

    by_user: dict[int, dict[str, Any]] = {}
    for row in rows:
        platform = row.get("platform") or ""
        if platform not in platforms:
            continue

        if q and not _row_matches(row, q):
            continue

        uid = int(row["letta_user_id"])
        entry = by_user.get(uid)
        if entry is None:
            entry = {
                "letta_user_id": uid,
                "channels": [],
            }
            by_user[uid] = entry

        entry["channels"].append(
            {
                "profile_id": row["id"],
                "platform": platform,
                "platform_user_id": row.get("platform_user_id"),
                "username": row.get("username"),
                "display_name": row.get("display_name"),
                "last_active": row.get("last_active"),
            }
        )

    users = list(by_user.values())
    # Prefer users with a display/username match ordering already from list_platform_profiles
    return users[:limit]


def _row_matches(row: dict[str, Any], q: str) -> bool:
    haystacks = [
        str(row.get("username") or ""),
        str(row.get("display_name") or ""),
        str(row.get("platform_user_id") or ""),
        str(row.get("platform") or ""),
        str(row.get("letta_user_id") or ""),
        str(row.get("id") or ""),
    ]
    return any(q in h.lower() for h in haystacks)
