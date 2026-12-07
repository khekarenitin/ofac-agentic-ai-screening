
from unittest.mock import MagicMock, patch

import pytest

from app.interfaces.mcp import server


# ---------------------------------------------------------
# MCP watchlist tool
# ---------------------------------------------------------

@patch("app.interfaces.mcp.server.search_watchlist_impl")
def test_search_watchlist_success(mock_search):
    expected = {
        "matches": [{"entity_id": 101, "name": "HIZBALLAH"}]
    }
    mock_search.return_value = expected

    result = server.search_watchlist(
        name="HIZBALLAH",
        country="Lebanon",
    )

    assert result == expected
    mock_search.assert_called_once_with(
        name="HIZBALLAH",
        country="Lebanon",
    )


@patch("app.interfaces.mcp.server.search_watchlist_impl")
def test_search_watchlist_with_default_country(mock_search):
    mock_search.return_value = {"matches": []}

    result = server.search_watchlist(name="John Smith")

    assert result == {"matches": []}
    mock_search.assert_called_once_with(
        name="John Smith",
        country="",
    )


@patch("app.interfaces.mcp.server.search_watchlist_impl")
def test_search_watchlist_propagates_error(mock_search):
    mock_search.side_effect = RuntimeError("Watchlist unavailable")

    with pytest.raises(RuntimeError, match="Watchlist unavailable"):
        server.search_watchlist(name="HIZBALLAH")


# ---------------------------------------------------------
# MCP server lifespan
# ---------------------------------------------------------

@pytest.mark.asyncio
async def test_lifespan_opens_and_closes_database_pool():
    with (
        patch.object(server.db_manager, "open_pool") as open_pool,
        patch.object(server.db_manager, "close_pool") as close_pool,
    ):
        async with server.lifespan(server.mcp):
            open_pool.assert_called_once()
            close_pool.assert_not_called()

        close_pool.assert_called_once()


@pytest.mark.asyncio
async def test_lifespan_closes_pool_when_exception_occurs():
    with (
        patch.object(server.db_manager, "open_pool") as open_pool,
        patch.object(server.db_manager, "close_pool") as close_pool,
    ):
        with pytest.raises(RuntimeError, match="Startup task failed"):
            async with server.lifespan(server.mcp):
                open_pool.assert_called_once()
                raise RuntimeError("Startup task failed")

        close_pool.assert_called_once()


@pytest.mark.asyncio
async def test_lifespan_propagates_database_open_error():
    with (
        patch.object(
            server.db_manager,
            "open_pool",
            side_effect=RuntimeError("Database connection failed"),
        ) as open_pool,
        patch.object(server.db_manager, "close_pool") as close_pool,
    ):
        with pytest.raises(
            RuntimeError,
            match="Database connection failed",
        ):
            async with server.lifespan(server.mcp):
                pass

        open_pool.assert_called_once()
        close_pool.assert_not_called()
