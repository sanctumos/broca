"""SEP service facade — lookup + proactive send for control plane / MCP."""

from __future__ import annotations

import logging
from typing import Any

from runtime.core.proactive_send import ProactiveSendError, send_to_profile
from runtime.core.sep_lookup import lookup_users

logger = logging.getLogger(__name__)

_SERVICE: "SepService | None" = None


def get_sep_service() -> "SepService | None":
    return _SERVICE


def set_sep_service(service: "SepService | None") -> None:
    global _SERVICE
    _SERVICE = service


class SepService:
    """Bound to a live PluginManager inside the Broca process."""

    def __init__(self, plugin_manager: Any):
        self.plugin_manager = plugin_manager

    def sendable_platforms(self) -> list[str]:
        return self.plugin_manager.list_sendable_platforms()

    async def lookup_users(
        self, *, query: str | None = None, limit: int = 50
    ) -> dict[str, Any]:
        platforms = self.sendable_platforms()
        users = await lookup_users(
            sendable_platforms=platforms, query=query, limit=limit
        )
        return {
            "ok": True,
            "sendable_platforms": platforms,
            "users": users,
            "count": len(users),
        }

    async def send_message(
        self,
        *,
        text: str,
        profile_id: int | None = None,
        platform: str | None = None,
        platform_user_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            result = await send_to_profile(
                plugin_manager=self.plugin_manager,
                profile_id=profile_id,
                platform=platform,
                platform_user_id=platform_user_id,
                text=text,
            )
            return result
        except ProactiveSendError as exc:
            return {"ok": False, "error": str(exc)}
