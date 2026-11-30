"""Proactive (mid-turn) outbound delivery — SEP side-send.

Bypasses QueueProcessor._route_response (which always targets the inbound
speaker). Calls the same platform handler plugins register via
``get_message_handler`` / PluginManager, with an explicit target profile.

Transcript: writes a Broca ``messages`` row for the outbound text.
"""

from __future__ import annotations

import logging
from typing import Any

from database.operations.messages import insert_message, mark_message_processed
from database.operations.users import get_platform_profile

logger = logging.getLogger(__name__)


class ProactiveSendError(Exception):
    """Raised when a SEP side-send cannot be delivered."""


async def send_to_profile(
    *,
    plugin_manager: Any,
    profile_id: int | None = None,
    platform: str | None = None,
    platform_user_id: str | None = None,
    text: str,
) -> dict[str, Any]:
    """Deliver ``text`` to a Broca platform profile now.

    Resolve target by ``profile_id`` or (``platform``, ``platform_user_id``).
    Platform must have a registered message handler (sendable channel).

    Returns:
        Dict with message_id, profile_id, platform, platform_user_id.

    Raises:
        ProactiveSendError: on missing profile, non-sendable platform, or handler failure.
    """
    text = (text or "").strip()
    if not text:
        raise ProactiveSendError("text is required")

    if not plugin_manager:
        raise ProactiveSendError("plugin_manager is required")

    profile = await _resolve_profile(
        profile_id=profile_id,
        platform=platform,
        platform_user_id=platform_user_id,
    )
    if profile is None:
        raise ProactiveSendError("platform profile not found")

    handler = plugin_manager.get_platform_handler(profile.platform)
    if not handler:
        raise ProactiveSendError(
            f"platform {profile.platform!r} has no send handler "
            "(not a legitimate SEP channel)"
        )

    message_id = await insert_message(
        letta_user_id=profile.letta_user_id,
        platform_profile_id=profile.id,
        role="assistant",
        message=text,
    )
    await mark_message_processed(message_id, agent_response=text)

    try:
        await handler(text, profile, message_id)
    except Exception as exc:
        logger.exception(
            "SEP proactive send failed platform=%s profile_id=%s message_id=%s",
            profile.platform,
            profile.id,
            message_id,
        )
        raise ProactiveSendError(f"send failed: {exc}") from exc

    return {
        "ok": True,
        "message_id": message_id,
        "profile_id": profile.id,
        "letta_user_id": profile.letta_user_id,
        "platform": profile.platform,
        "platform_user_id": profile.platform_user_id,
        "username": profile.username,
        "display_name": profile.display_name,
    }


async def _resolve_profile(
    *,
    profile_id: int | None,
    platform: str | None,
    platform_user_id: str | None,
):
    if profile_id is not None:
        return await get_platform_profile(int(profile_id))

    if platform and platform_user_id is not None:
        from database.operations.users import get_platform_profile_by_keys

        return await get_platform_profile_by_keys(str(platform), str(platform_user_id))

    raise ProactiveSendError(
        "provide profile_id or both platform and platform_user_id"
    )
