
import logging
from contextlib import asynccontextmanager

from fastmcp import FastMCP

from app.infrastructure.config.logging_config import configure_logging
from app.infrastructure.database.connection import db_manager
from app.infrastructure.watchlist.watchlist_factory import (
    search_watchlist as search_watchlist_impl
)


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(server):
    logger.info("MCP server startup initiated")

    # Initialize the database pool when the MCP server starts.
    db_manager.open_pool()

    try:
        logger.info("MCP server database pool initialized")
        yield {}
    finally:
        db_manager.close_pool()
        logger.info("MCP server database pool closed")


mcp = FastMCP(
    "OFAC Screening Server",
    lifespan=lifespan
)


@mcp.tool
def search_watchlist(name: str, country: str = "") -> dict:
    """
    Search the OFAC watchlist for an individual or entity.

    Args:
        name: Name of the individual or entity.
        country: Country associated with the party, if available.
    """
    return search_watchlist_impl(name=name, country=country)


if __name__ == "__main__":
    configure_logging()
    logger.info("Starting OFAC MCP server using stdio transport")
    mcp.run(transport="stdio")
