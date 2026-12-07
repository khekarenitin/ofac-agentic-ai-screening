
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]


async def run():

    # Configure the MCP server subprocess
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.interfaces.mcp.server"],
        cwd=str(PROJECT_ROOT)
    )

    # Start server and establish stdio connection
    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            # Initialize MCP session
            init_result = await session.initialize()

            print("\nConnected to MCP server")
            print(f"Server: {init_result.server_info.name}")
            print(f"Version: {init_result.server_info.version}")

            # Discover available tools
            tools_result = await session.list_tools()

            print("\nAvailable MCP tools:")

            for tool in tools_result.tools:
                print(f"\nTool: {tool.name}")
                print(f"Description: {tool.description}")
                print(f"Input schema: {tool.input_schema}")

            # Invoke MCP tool
            print("\nCalling search_watchlist...")

            result = await session.call_tool(
                "search_watchlist",
                arguments={"name": "Priya Sharma", "country": "India"}
                # arguments={
                #     "name": "HIZBALLAH",
                #     "country": "Lebanon"
                # }
            )

            print("\nTool execution result:")
            print(f"Error: {result.is_error}")

            for item in result.content:
                if hasattr(item, "text"):
                    print(item.text)


if __name__ == "__main__":
    asyncio.run(run())
