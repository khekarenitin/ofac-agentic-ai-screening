
"""tools.py - Provider-specific tool schemas and a common safe dispatcher."""

import logging
from time import perf_counter

from app.infrastructure.watchlist.watchlist_factory import search_watchlist

logger = logging.getLogger(__name__)

def claude_tools():
    """Tool schema for Anthropic Claude."""
    return [
        {
            "name": "search_watchlist",
            "description": (
                "Fuzzy-search the sanctions watchlist for a person or company name. "
                "Returns top candidate entries with a 0-100 name similarity score and "
                "whether the country matches. Always call this before deciding."
            ),
            "input_schema": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Name to screen"
                    },
                    "country": {
                        "type": "string",
                        "description": "Country of the party, if known"
                    },
                },
                "required": ["name"],
            },
        }
    ]


def ollama_tools():
    """Tool schema for Ollama."""
    return [
        {
            "type": "function",
            "function": {
                "name": "search_watchlist",
                "description": (
                    "Fuzzy-search the sanctions watchlist for a person or company name. "
                    "Returns top candidate entries with a 0-100 name similarity score and "
                    "whether the country matches. Always call this before deciding."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Name to screen"
                        },
                        "country": {
                            "type": "string",
                            "description": "Country of the party, if known"
                        },
                    },
                    "required": ["name"],
                },
            },
        }
    ]


def get_tools(provider):
    provider = provider.upper()

    if provider == "CLAUDE":
        return claude_tools()

    if provider == "OLLAMA":
        return ollama_tools()

    raise ValueError(f"Unsupported LLM provider: {provider}")


# Common tool registry: independent of the LLM provider.
_REGISTRY = {
    "search_watchlist": search_watchlist
}


def run_tool(name: str, arguments: dict):
    """Execute a tool requested by the model. Unknown tools return an error."""

    func = _REGISTRY.get(name)

    if func is None:
        logger.warning("Unknown tool requested: %s", name)
        return {"error": f"unknown tool: {name}"}

    start_time = perf_counter()

    try:
        logger.debug("Executing tool: %s", name)

        result = func(**arguments)

        duration = perf_counter() - start_time

        logger.info(
            "Tool execution completed: %s | Duration: %.4fs",
            name,
            duration,
        )

        return result

    except TypeError:
        duration = perf_counter() - start_time

        logger.exception(
            "Invalid arguments supplied to tool: %s | Duration: %.4fs",
            name,
            duration,
        )

        return {"error": "bad arguments supplied to tool"}

    except Exception:
        duration = perf_counter() - start_time

        logger.exception(
            "Tool execution failed: %s | Duration: %.4fs",
            name,
            duration,
        )

        return {"error": "Tool execution failed"}

def search_watchlist_tool(name: str, country: str = "") -> dict:
    """
    Search the sanctions watchlist for a person or company.

    Returns candidate entries with name similarity scores
    and country comparison information.
    """
    return search_watchlist(name=name, country=country)