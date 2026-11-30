"""Human core-memory block value helpers.

Broca used to wrap human blocks in a JSON envelope (``type=human_core``).
That JSON showed up verbatim in ADE / the agent context. Human blocks are
plain prose only — unwrap legacy JSON when reading; never write it again.
"""

from __future__ import annotations

import json
from typing import Any, Optional


def _legacy_data(parsed: dict[str, Any]) -> Optional[dict[str, Any]]:
    if parsed.get("type") == "human_core":
        data = parsed.get("data")
        return data if isinstance(data, dict) else None
    # Older shape: {"data": {"content": ...}} only
    data = parsed.get("data")
    if (
        isinstance(data, dict)
        and "content" in data
        and set(parsed.keys()) <= {"type", "data"}
    ):
        return data
    return None


def is_legacy_human_core_json(raw: Optional[str]) -> bool:
    """True when value is the old human_core JSON wrapper."""
    if not raw:
        return False
    stripped = str(raw).strip()
    if not stripped.startswith("{"):
        return False
    try:
        parsed = json.loads(stripped)
    except (TypeError, ValueError, json.JSONDecodeError):
        return False
    return isinstance(parsed, dict) and _legacy_data(parsed) is not None


def unwrap_human_block_value(raw: Optional[str]) -> str:
    """Return plain prose from a human block value (legacy JSON or text)."""
    if raw is None:
        return ""
    text = str(raw)
    if not text.strip():
        return ""
    stripped = text.strip()
    if not stripped.startswith("{"):
        return text
    try:
        parsed = json.loads(stripped)
    except (TypeError, ValueError, json.JSONDecodeError):
        return text
    if not isinstance(parsed, dict):
        return text
    data = _legacy_data(parsed)
    if data is None:
        return text
    content = data.get("content")
    return str(content) if content is not None else text


def parse_legacy_human_core(raw: Optional[str]) -> tuple[Optional[str], str]:
    """Return (created_at, content) from legacy JSON or plain text."""
    if not raw:
        return None, ""
    text = str(raw)
    stripped = text.strip()
    if not stripped.startswith("{"):
        return None, text
    try:
        parsed = json.loads(stripped)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None, text
    if not isinstance(parsed, dict):
        return None, text
    data = _legacy_data(parsed)
    if data is None:
        return None, text
    created = data.get("created_at")
    content = data.get("content")
    if content is None:
        return (str(created) if created else None), text
    return (str(created) if created else None), str(content)
