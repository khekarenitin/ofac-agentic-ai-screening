
import logging
import sys
from pathlib import Path
from time import perf_counter

from fastmcp.client.transports import StdioTransport
from langchain.mcp import MCPAdapter

logger = logging.getLogger(__name__)


class StudioWatchlistTool:
    """Provides the MCP watchlist tool to LangGraph."""

    async def ainvoke(self, arguments: dict):
        start_time = perf_counter()

        logger.info("Starting MCP stdio connection for watchlist tool")

        try:
            project_root = Path(__file__).resolve().parents[2]

            transport = StdioTransport(
                command=sys.executable,
                args=["-m", "app.interfaces.mcp.server"],
                cwd=str(project_root),
            )

            async with MCPAdapter(transport) as adapter:
                tools = await adapter.list_tools()

                watchlist_tool = next(
                    (
                        item for item in tools
                        if item.name == "search_watchlist"
                    ),
                    None,
                )

                if watchlist_tool is None:
                    raise RuntimeError(
                        "MCP server did not expose search_watchlist"
                    )

                logger.info("MCP watchlist tool discovered successfully")

                result = await watchlist_tool.ainvoke(arguments)

                logger.info(
                    "MCP stdio tool invocation completed. Duration: %.3fs",
                    perf_counter() - start_time,
                )

                return result

        except Exception:
            logger.exception(
                "MCP stdio watchlist invocation failed. Duration: %.3fs",
                perf_counter() - start_time,
            )
            raise
