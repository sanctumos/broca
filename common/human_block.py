"""Human core-memory block value helpers.

Broca used to wrap human blocks in a JSON envelope (``type=human_core``).
That JSON showed up verbatim in ADE / the agent context. Human blocks are
plain prose only — unwrap legacy JSON when reading; never write it again.

Some production values are *broken* JSON (raw newlines inside the content
string, or prose appended after the closing ``}``). Unwrap still recovers
the prose for those.
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

_HUMAN_CORE_PREFIX = re.compile(
    r'^\s*\{\s*"type"\s*:\s*"human_core"',
    re.DOTALL,
)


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


def _looks_like_human_core_envelope(raw: str) -> bool:
    stripped = raw.strip()
    if not stripped.startswith("{"):
        return False
    if _HUMAN_CORE_PREFIX.search(stripped):
        return True
    # Compact / odd spacing still usually contains this marker near the start
    head = stripped[:80]
    return '"human_core"' in head and '"type"' in head


def _parse_json_string_at(s: str, start: int) -> tuple[str, int] | None:
    """Parse a JSON string starting at ``start`` (must be ``"``). Allow raw controls."""
    if start >= len(s) or s[start] != '"':
        return None
    i = start + 1
    out: list[str] = []
    while i < len(s):
        c = s[i]
        if c == "\\":
            if i + 1 >= len(s):
                out.append("\\")
                i += 1
                continue
            n = s[i + 1]
            escapes = {
                "n": "\n",
                "t": "\t",
                "r": "\r",
                '"': '"',
                "\\": "\\",
                "/": "/",
                "b": "\b",
                "f": "\f",
            }
            if n in escapes:
                out.append(escapes[n])
                i += 2
                continue
            if n == "u" and i + 5 < len(s):
                hexpart = s[i + 2 : i + 6]
                try:
                    out.append(chr(int(hexpart, 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(n)
            i += 2
            continue
        if c == '"':
            return "".join(out), i + 1
        # Raw control characters (illegal in JSON) — keep as-is
        out.append(c)
        i += 1
    return "".join(out), i


def _loose_extract_human_core(text: str) -> Optional[dict[str, Any]]:
    """Best-effort extract of name/content from a human_core blob (even if invalid JSON)."""
    if not _looks_like_human_core_envelope(text):
        return None
    data: dict[str, Any] = {}
    for key in ("name", "created_at", "content"):
        m = re.search(rf'"{key}"\s*:\s*', text)
        if not m:
            continue
        pos = m.end()
        while pos < len(text) and text[pos] in " \t":
            pos += 1
        if pos >= len(text):
            continue
        if text[pos] == '"':
            parsed = _parse_json_string_at(text, pos)
            if parsed is None:
                continue
            val, end = parsed
            data[key] = val
            if key == "content":
                # Trailing prose after the JSON object (Extra data case)
                rest = text[end:]
                # Skip closing braces / commas / whitespace of the envelope
                rest = re.sub(r'^[\s\}\],]*', "", rest)
                if rest.strip():
                    data[key] = val + ("\n" if not val.endswith("\n") else "") + rest.strip()
        else:
            # Non-string JSON value — rare for these fields
            continue
    return data if data else None


def _try_parse_envelope(text: str) -> Optional[dict[str, Any]]:
    stripped = text.strip()
    if not stripped.startswith("{"):
        return None
    # Strict
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            data = _legacy_data(parsed)
            if data is not None:
                return data
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    # Trailing garbage after a valid object
    try:
        parsed, end = json.JSONDecoder().raw_decode(stripped)
        if isinstance(parsed, dict):
            data = _legacy_data(parsed)
            if data is not None:
                trailing = stripped[end:].strip()
                if trailing:
                    content = data.get("content")
                    if content is None:
                        data = dict(data)
                        data["content"] = trailing
                    else:
                        data = dict(data)
                        c = str(content)
                        data["content"] = c + ("\n" if not c.endswith("\n") else "") + trailing
                return data
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    return _loose_extract_human_core(stripped)


def is_legacy_human_core_json(raw: Optional[str]) -> bool:
    """True when value is the old human_core JSON wrapper (valid or broken)."""
    if not raw:
        return False
    text = str(raw)
    if not _looks_like_human_core_envelope(text):
        return False
    return _try_parse_envelope(text) is not None


def unwrap_human_block_value(raw: Optional[str]) -> str:
    """Return plain prose from a human block value (legacy JSON or text)."""
    if raw is None:
        return ""
    text = str(raw)
    if not text.strip():
        return ""
    data = _try_parse_envelope(text)
    if data is None:
        return text
    content = data.get("content")
    if content is not None and str(content).strip():
        return str(content)
    # Envelope without content — fall back to a minimal About Me line.
    name = data.get("name")
    if name:
        return f"About Me ({name})"
    return ""


def parse_legacy_human_core(raw: Optional[str]) -> tuple[Optional[str], str]:
    """Return (created_at, content) from legacy JSON or plain text."""
    if not raw:
        return None, ""
    text = str(raw)
    data = _try_parse_envelope(text)
    if data is None:
        return None, text
    created = data.get("created_at")
    content = data.get("content")
    if content is None or not str(content).strip():
        name = data.get("name")
        fallback = f"About Me ({name})" if name else text
        return (str(created) if created else None), fallback
    return (str(created) if created else None), str(content)
