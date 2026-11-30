"""SEP lookup + proactive send + control dispatch."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from runtime.core.proactive_send import ProactiveSendError, send_to_profile
from runtime.core.sep_control import handle_sep_request
from runtime.core.sep_lookup import lookup_users
from runtime.core.sep_service import SepService, set_sep_service


@pytest.mark.asyncio
async def test_lookup_users_only_sendable_platforms(monkeypatch):
    async def fake_list():
        return [
            {
                "id": 1,
                "letta_user_id": 10,
                "platform": "telegram",
                "platform_user_id": "111",
                "username": "mark",
                "display_name": "Mark",
                "last_active": "2026-01-01",
            },
            {
                "id": 2,
                "letta_user_id": 10,
                "platform": "ghost_channel",
                "platform_user_id": "x",
                "username": "mark",
                "display_name": "Mark",
                "last_active": None,
            },
            {
                "id": 3,
                "letta_user_id": 20,
                "platform": "telegram",
                "platform_user_id": "222",
                "username": "otto",
                "display_name": "Otto",
                "last_active": None,
            },
        ]

    monkeypatch.setattr(
        "runtime.core.sep_lookup.list_platform_profiles", fake_list
    )
    users = await lookup_users(sendable_platforms={"telegram"}, query="mark")
    assert len(users) == 1
    assert users[0]["letta_user_id"] == 10
    assert len(users[0]["channels"]) == 1
    assert users[0]["channels"][0]["platform"] == "telegram"


@pytest.mark.asyncio
async def test_lookup_empty_without_sendable(monkeypatch):
    async def fake_list():
        return [
            {
                "id": 1,
                "letta_user_id": 10,
                "platform": "telegram",
                "platform_user_id": "111",
                "username": "mark",
                "display_name": "Mark",
                "last_active": None,
            }
        ]

    monkeypatch.setattr(
        "runtime.core.sep_lookup.list_platform_profiles", fake_list
    )
    assert await lookup_users(sendable_platforms=set()) == []


@pytest.mark.asyncio
async def test_send_to_profile_writes_transcript_and_calls_handler(monkeypatch):
    profile = SimpleNamespace(
        id=5,
        letta_user_id=9,
        platform="telegram",
        platform_user_id="424572255",
        username="AskDoctorBitcoin",
        display_name="Mark",
    )
    handler = AsyncMock()
    pm = MagicMock()
    pm.get_platform_handler.return_value = handler

    monkeypatch.setattr(
        "runtime.core.proactive_send.get_platform_profile",
        AsyncMock(return_value=profile),
    )
    monkeypatch.setattr(
        "runtime.core.proactive_send.insert_message",
        AsyncMock(return_value=77),
    )
    mark = AsyncMock()
    monkeypatch.setattr(
        "runtime.core.proactive_send.mark_message_processed", mark
    )

    result = await send_to_profile(
        plugin_manager=pm, profile_id=5, text="Repeat: harbor pine"
    )
    assert result["ok"] is True
    assert result["message_id"] == 77
    mark.assert_awaited_once_with(77, agent_response="Repeat: harbor pine")
    handler.assert_awaited_once_with("Repeat: harbor pine", profile, 77)


@pytest.mark.asyncio
async def test_send_rejects_non_sendable_platform(monkeypatch):
    profile = SimpleNamespace(
        id=5,
        letta_user_id=9,
        platform="nope",
        platform_user_id="1",
        username="x",
        display_name="x",
    )
    pm = MagicMock()
    pm.get_platform_handler.return_value = None
    monkeypatch.setattr(
        "runtime.core.proactive_send.get_platform_profile",
        AsyncMock(return_value=profile),
    )
    with pytest.raises(ProactiveSendError, match="no send handler"):
        await send_to_profile(plugin_manager=pm, profile_id=5, text="hi")


@pytest.mark.asyncio
async def test_send_requires_text(monkeypatch):
    pm = MagicMock()
    with pytest.raises(ProactiveSendError, match="text is required"):
        await send_to_profile(plugin_manager=pm, profile_id=1, text="  ")


@pytest.mark.asyncio
async def test_sep_service_and_control_dispatch(monkeypatch):
    pm = MagicMock()
    pm.list_sendable_platforms.return_value = ["telegram"]
    service = SepService(pm)
    set_sep_service(service)

    monkeypatch.setattr(
        "runtime.core.sep_service.lookup_users",
        AsyncMock(
            return_value=[
                {
                    "letta_user_id": 1,
                    "channels": [
                        {
                            "profile_id": 1,
                            "platform": "telegram",
                            "platform_user_id": "1",
                        }
                    ],
                }
            ]
        ),
    )
    looked = await handle_sep_request(
        {"method": "lookup_users", "params": {"query": "m"}}
    )
    assert looked["ok"] is True
    assert looked["count"] == 1

    monkeypatch.setattr(
        "runtime.core.sep_service.send_to_profile",
        AsyncMock(
            return_value={
                "ok": True,
                "message_id": 1,
                "profile_id": 1,
                "platform": "telegram",
                "platform_user_id": "1",
            }
        ),
    )
    sent = await handle_sep_request(
        {
            "method": "send_message",
            "params": {"profile_id": 1, "text": "ping"},
        }
    )
    assert sent["ok"] is True

    health = await handle_sep_request({"method": "health"})
    assert health["ok"] is True
    assert "telegram" in health["sendable_platforms"]

    set_sep_service(None)


def test_plugin_manager_sendable_platforms():
    from runtime.core.plugin import PluginManager

    pm = PluginManager()
    pm._platform_handlers["telegram"] = AsyncMock()
    pm._platform_handlers["ade"] = AsyncMock()
    assert pm.can_send("telegram")
    assert not pm.can_send("missing")
    assert pm.list_sendable_platforms() == ["ade", "telegram"]
