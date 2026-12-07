
import importlib
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture
def studio_module():
    module_name = "app.interfaces.studio_graph"

    # Ensure the module is imported afresh for each test.
    sys.modules.pop(module_name, None)

    fake_client = MagicMock(name="llm_client")
    fake_graph = MagicMock(name="screening_graph")

    with (
        patch(
            "app.infrastructure.agent.llm_client.get_client",
            return_value=(fake_client, None),
        ) as mock_get_client,
        patch(
            "app.application.screening.graph.build_payment_screening_graph",
            return_value=fake_graph,
        ) as mock_build_graph,
    ):
        module = importlib.import_module(module_name)

        yield (
            module,
            fake_client,
            fake_graph,
            mock_get_client,
            mock_build_graph,
        )

    sys.modules.pop(module_name, None)


def test_studio_graph_initializes_application_graph(studio_module):
    (
        module,
        fake_client,
        fake_graph,
        mock_get_client,
        mock_build_graph,
    ) = studio_module

    # One call can originate from the imported application graph's
    # dependency chain, and another from studio_graph itself.
    mock_get_client.assert_called_once_with()

    mock_build_graph.assert_called_once()
    assert mock_build_graph.call_args.args[0] is fake_client
    assert isinstance(mock_build_graph.call_args.args[1], module.StudioWatchlistTool)

    assert module.graph is fake_graph


def test_studio_watchlist_tool_uses_expected_transport(studio_module):
    module, *_ = studio_module

    tool = module.StudioWatchlistTool()

    assert hasattr(tool, "ainvoke")


@pytest.mark.asyncio
async def test_studio_watchlist_tool_invokes_mcp_search_tool(studio_module):
    module, *_ = studio_module

    fake_watchlist_tool = MagicMock()
    fake_watchlist_tool.name = "search_watchlist"
    fake_watchlist_tool.ainvoke = AsyncMock(
        return_value={"results": [{"name": "HIZBALLAH"}]}
    )

    fake_adapter = MagicMock()
    fake_adapter.__aenter__ = AsyncMock(return_value=fake_adapter)
    fake_adapter.__aexit__ = AsyncMock(return_value=None)
    fake_adapter.list_tools = AsyncMock(return_value=[fake_watchlist_tool])

    arguments = {"name": "HIZBALLAH", "country": "Lebanon"}

    with patch.object(module, "MCPAdapter", return_value=fake_adapter):
        result = await module.StudioWatchlistTool().ainvoke(arguments)

    assert result == {"results": [{"name": "HIZBALLAH"}]}
    fake_adapter.list_tools.assert_awaited_once()
    fake_watchlist_tool.ainvoke.assert_awaited_once_with(arguments)


@pytest.mark.asyncio
async def test_studio_watchlist_tool_raises_when_tool_missing(studio_module):
    module, *_ = studio_module

    fake_adapter = MagicMock()
    fake_adapter.__aenter__ = AsyncMock(return_value=fake_adapter)
    fake_adapter.__aexit__ = AsyncMock(return_value=None)
    fake_adapter.list_tools = AsyncMock(return_value=[])

    with patch.object(module, "MCPAdapter", return_value=fake_adapter):
        with pytest.raises(
            RuntimeError,
            match="MCP server did not expose search_watchlist",
        ):
            await module.StudioWatchlistTool().ainvoke({"name": "HIZBALLAH"})


@pytest.mark.asyncio
async def test_studio_watchlist_tool_propagates_mcp_error(studio_module):
    module, *_ = studio_module

    fake_adapter = MagicMock()
    fake_adapter.__aenter__ = AsyncMock(return_value=fake_adapter)
    fake_adapter.__aexit__ = AsyncMock(return_value=None)
    fake_adapter.list_tools = AsyncMock(
        side_effect=RuntimeError("MCP server unavailable")
    )

    with patch.object(module, "MCPAdapter", return_value=fake_adapter):
        with pytest.raises(RuntimeError, match="MCP server unavailable"):
            await module.StudioWatchlistTool().ainvoke({"name": "HIZBALLAH"})
