"""Unit tests for database user operations."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from database.operations.users import (
    get_or_create_letta_user,
)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_or_create_letta_user_new_user(temp_db):
    """Test creating a new Letta user with mocked Letta client."""
    mock_client = MagicMock()
    mock_client.create_identity = AsyncMock(return_value=MagicMock(id="identity-1"))
    mock_client.blocks.create.return_value = MagicMock(id="block-1")

    with patch(
        "database.operations.users.get_letta_client",
        return_value=mock_client,
    ):
        user = await get_or_create_letta_user(
            username="testuser",
            display_name="Test User",
            platform_user_id="telegram_123",
        )
        assert user is not None
        mock_client.blocks.create.assert_called_once()
        kwargs = mock_client.blocks.create.call_args.kwargs
        assert kwargs["label"] == "human"
        value = kwargs["value"]
        assert isinstance(value, str)
        assert not value.lstrip().startswith("{")
        assert "human_core" not in value
        assert "About Me (Test, User)" in value
        assert "telegram_123" in value


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_user_details(temp_db):
    """Test getting user details."""
    # This test will need to be implemented based on the actual function
    pass


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_all_users(temp_db):
    """Test getting all users."""
    # This test will need to be implemented based on the actual function
    pass


@pytest.mark.unit
@pytest.mark.asyncio
async def test_get_platform_profile_id(temp_db):
    """Test getting platform profile ID."""
    # This test will need to be implemented based on the actual function
    pass
