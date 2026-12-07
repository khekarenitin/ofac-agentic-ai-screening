import asyncio
import sys
from pathlib import Path

from fastmcp.client.transports import StdioTransport
from langchain.mcp import MCPAdapter


PROJECT_ROOT = Path(__file__).resolve().parents[1]


async def main():
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "app.interfaces.mcp.server"],
        cwd=str(PROJECT_ROOT)
    )

    async with MCPAdapter(transport) as adapter:
        tools = await adapter.list_tools()

        result = await tools[0].ainvoke({
            "name": "HIZBALLAH",
            "country": "Lebanon"
        })

        print("\nTool execution result:")
        print(result)

        print("\nDiscovered LangChain tools:")
        for tool in tools:
            print(f"Name: {tool.name}")
            print(f"Description: {tool.description}")
            print(f"Schema: {tool.args_schema}")


if __name__ == "__main__":
    asyncio.run(main())