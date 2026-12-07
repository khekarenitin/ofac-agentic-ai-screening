
from unittest.mock import MagicMock, patch

import pytest

from app.infrastructure.agent import tools as agent_tools


# ---------------------------------------------------------------------
# Provider tool schemas
# ---------------------------------------------------------------------

def test_claude_tools_returns_watchlist_tool_schema():
    result = agent_tools.claude_tools()

    assert len(result) == 1

    schema = result[0]

    assert schema["name"] == "search_watchlist"
    assert "input_schema" in schema
    assert schema["input_schema"]["type"] == "object"
    assert "name" in schema["input_schema"]["properties"]
    assert "country" in schema["input_schema"]["properties"]
    assert schema["input_schema"]["required"] == ["name"]


def test_ollama_tools_returns_function_tool_schema():
    result = agent_tools.ollama_tools()

    assert len(result) == 1

    schema = result[0]

    assert schema["type"] == "function"
    assert schema["function"]["name"] == "search_watchlist"
    assert schema["function"]["parameters"]["type"] == "object"
    assert schema["function"]["parameters"]["required"] == ["name"]


def test_get_tools_returns_claude_tools():
    with patch.object(
        agent_tools,
        "claude_tools",
        return_value=["claude-tool"],
    ) as mock_claude:
        result = agent_tools.get_tools("CLAUDE")

    assert result == ["claude-tool"]
    mock_claude.assert_called_once_with()


def test_get_tools_returns_ollama_tools():
    with patch.object(
        agent_tools,
        "ollama_tools",
        return_value=["ollama-tool"],
    ) as mock_ollama:
        result = agent_tools.get_tools("OLLAMA")

    assert result == ["ollama-tool"]
    mock_ollama.assert_called_once_with()


def test_get_tools_is_case_insensitive():
    with patch.object(
        agent_tools,
        "ollama_tools",
        return_value=["ollama-tool"],
    ):
        result = agent_tools.get_tools("ollama")

    assert result == ["ollama-tool"]


def test_get_tools_rejects_unsupported_provider():
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        agent_tools.get_tools("UNKNOWN")


# ---------------------------------------------------------------------
# Common tool dispatcher
# ---------------------------------------------------------------------

def test_run_tool_executes_registered_tool():
    mock_tool = MagicMock(return_value={"results": []})

    with patch.dict(
        agent_tools._REGISTRY,
        {"search_watchlist": mock_tool},
    ):
        result = agent_tools.run_tool(
            "search_watchlist",
            {"name": "HIZBALLAH", "country": "Lebanon"},
        )

    assert result == {"results": []}
    mock_tool.assert_called_once_with(
        name="HIZBALLAH",
        country="Lebanon",
    )


def test_run_tool_returns_error_for_unknown_tool():
    result = agent_tools.run_tool(
        "unknown_tool",
        {},
    )

    assert result == {"error": "unknown tool: unknown_tool"}


def test_run_tool_returns_error_for_bad_arguments():
    mock_tool = MagicMock(
        side_effect=TypeError("unexpected argument")
    )

    with patch.dict(
        agent_tools._REGISTRY,
        {"search_watchlist": mock_tool},
    ):
        result = agent_tools.run_tool(
            "search_watchlist",
            {"invalid": "argument"},
        )

    assert "error" in result
    assert "bad arguments" in result["error"]


def test_search_watchlist_tool_delegates_to_watchlist():
    expected = {"source": "postgres", "candidates": []}

    with patch.object(
        agent_tools,
        "search_watchlist",
        return_value=expected,
    ) as mock_search:
        result = agent_tools.search_watchlist_tool(
            "HIZBALLAH",
            "Lebanon",
        )

    assert result == expected
    mock_search.assert_called_once_with(
        name="HIZBALLAH",
        country="Lebanon",
    )


def test_search_watchlist_tool_uses_default_country():
    expected = {"source": "postgres", "candidates": []}

    with patch.object(
        agent_tools,
        "search_watchlist",
        return_value=expected,
    ) as mock_search:
        result = agent_tools.search_watchlist_tool("HIZBALLAH")

    assert result == expected
    mock_search.assert_called_once_with(
        name="HIZBALLAH",
        country="",
    )
