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
