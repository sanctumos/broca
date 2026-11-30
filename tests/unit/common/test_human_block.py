"""Human block plain-text unwrap helpers."""

from __future__ import annotations

import json

from common.human_block import (
    is_legacy_human_core_json,
    parse_legacy_human_core,
    unwrap_human_block_value,
)


def test_unwrap_legacy_json():
    raw = json.dumps(
        {
            "type": "human_core",
            "data": {
                "name": "Mark",
                "created_at": "2026-01-01T00:00:00",
                "content": "About Me (Mark)\nNotes here",
            },
        }
    )
    assert is_legacy_human_core_json(raw)
    assert unwrap_human_block_value(raw) == "About Me (Mark)\nNotes here"
    created, content = parse_legacy_human_core(raw)
    assert created == "2026-01-01T00:00:00"
    assert content == "About Me (Mark)\nNotes here"


def test_plain_text_passthrough():
    raw = "About Me (Mark)\nLikes coffee"
    assert not is_legacy_human_core_json(raw)
    assert unwrap_human_block_value(raw) == raw
    created, content = parse_legacy_human_core(raw)
    assert created is None
    assert content == raw


def test_unwrap_trailing_prose_after_json():
    raw = (
        '{"type": "human_core", "data": {"name": "rizzn", '
        '"created_at": "2026-08-28T01:34:58", "content": "About Me (rizzn)"}}\n'
        "Later note from Otto"
    )
    assert is_legacy_human_core_json(raw)
    plain = unwrap_human_block_value(raw)
    assert plain.startswith("About Me (rizzn)")
    assert "Later note from Otto" in plain


def test_unwrap_raw_newline_inside_content_string():
    # Illegal JSON (raw newline inside the string) — still recover prose.
    raw = (
        '{"type": "human_core", "data": {"name": "AskDoctorBitcoin", '
        '"created_at": "2026-02-16T19:45:55", "content": "About Me (AskDoctorBitcoin)\n'
        'This user\'s Telegram ID is: 424572255"}}'
    )
    assert is_legacy_human_core_json(raw)
    plain = unwrap_human_block_value(raw)
    assert "About Me (AskDoctorBitcoin)" in plain
    assert "424572255" in plain


def test_prose_mentioning_human_core_is_not_legacy():
    raw = (
        "2026-11-20: Bridge fixes. Do not reintroduce human_core JSON envelopes."
    )
    assert not is_legacy_human_core_json(raw)
    assert unwrap_human_block_value(raw) == raw
