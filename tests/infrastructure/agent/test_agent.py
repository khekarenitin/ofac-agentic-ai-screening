
import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from langchain_core.messages import ToolMessage

from app.infrastructure.agent import agent as agent_module
from app.infrastructure.agent.agent import (
    ScreeningDecision,
    _apply_guardrails,
    _run_demo_loop,
    _run_loop,
    _run_ollama_loop_async,
    create_watchlist_tool,
    screen_party,
)
from app.domain.screening.models import Decision


def search_call(output, step=0):
    return {
        "step": step,
        "tool": "search_watchlist",
        "input": {"name": "HIZBALLAH", "country": "Lebanon"},
        "output": output,
    }


# ---------------------------------------------------------------------
# Provider dispatch
# ---------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_loop_dispatches_to_ollama(monkeypatch):
    expected = {"decision": "CLEAR"}

    mock_loop = AsyncMock(return_value=expected)
    monkeypatch.setattr(agent_module, "_run_ollama_loop", mock_loop)

    result = await _run_loop(
        {"name": "John"},
        MagicMock(),
        [],
        "ollama",
        MagicMock(),
    )

    assert result == expected
    mock_loop.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_loop_dispatches_to_demo(monkeypatch):
    expected = {"decision": "CLEAR"}

    mock_loop = MagicMock(return_value=expected)
    monkeypatch.setattr(agent_module, "_run_demo_loop", mock_loop)

    result = await _run_loop(
        {"name": "John"},
        None,
        [],
        "demo",
    )

    assert result == expected
    mock_loop.assert_called_once()


@pytest.mark.asyncio
async def test_run_loop_rejects_unsupported_provider():
    with pytest.raises(ValueError, match="Unsupported provider"):
        await _run_loop({}, None, [], "UNKNOWN")


# ---------------------------------------------------------------------
# MCP watchlist tool
# ---------------------------------------------------------------------

@pytest.mark.asyncio
async def test_watchlist_tool_parses_json_string():
    party = {"name": "HIZBALLAH", "country": "Lebanon"}
    output = {"source": "postgres", "candidates": []}

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=json.dumps(output))

    calls = []
    watchlist_tool = create_watchlist_tool(party, calls, mcp_tool)

    result = await watchlist_tool.ainvoke({})

    assert json.loads(result) == output
    assert len(calls) == 1
    assert calls[0]["tool"] == "search_watchlist"
    mcp_tool.ainvoke.assert_awaited_once_with({
        "name": "HIZBALLAH",
        "country": "Lebanon",
    })


@pytest.mark.asyncio
async def test_watchlist_tool_parses_dictionary_response():
    output = {"source": "postgres", "candidates": []}

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=output)

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    result = await watchlist_tool.ainvoke({})

    assert json.loads(result) == output


@pytest.mark.asyncio
async def test_watchlist_tool_parses_mcp_text_blocks():
    output = {"source": "postgres", "candidates": []}

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=[
        {"type": "text", "text": json.dumps(output)}
    ])

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    result = await watchlist_tool.ainvoke({})

    assert json.loads(result) == output


@pytest.mark.asyncio
async def test_watchlist_tool_combines_multiple_text_blocks():
    output = {"source": "postgres", "candidates": []}

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=[
        {"type": "text", "text": '{"source": "postgres",'},
        {"type": "text", "text": '"candidates": []}'},
    ])

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    result = await watchlist_tool.ainvoke({})

    assert json.loads(result) == output

@pytest.mark.asyncio
async def test_watchlist_tool_uses_default_country():
    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value={"source": "postgres", "candidates": []})

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    await watchlist_tool.ainvoke({})

    mcp_tool.ainvoke.assert_awaited_once_with({
        "name": "John",
        "country": "",
    })


@pytest.mark.asyncio
async def test_watchlist_tool_caches_result():
    output = {"source": "postgres", "candidates": []}

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=output)

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    first = await watchlist_tool.ainvoke({})
    second = await watchlist_tool.ainvoke({})

    assert first == second
    mcp_tool.ainvoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_watchlist_tool_assesses_candidates(monkeypatch):
    raw_output = {
        "source": "postgres",
        "candidates": [{"entry_id": 1001}],
    }
    assessed_output = {
        "source": "postgres",
        "candidates": [{"entry_id": 1001, "name_score": 95}],
    }

    mock_assess = MagicMock(return_value=assessed_output)
    monkeypatch.setattr(agent_module, "assess_candidates", mock_assess)

    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=raw_output)

    party = {"name": "HIZBALLAH", "country": "Lebanon"}
    watchlist_tool = create_watchlist_tool(party, [], mcp_tool)

    result = await watchlist_tool.ainvoke({})

    mock_assess.assert_called_once_with(party, raw_output)
    assert json.loads(result) == assessed_output


@pytest.mark.asyncio
async def test_watchlist_tool_rejects_text_response_without_text_blocks():
    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=[
        {"type": "image", "data": "sample"}
    ])

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    with pytest.raises(RuntimeError, match="no text content"):
        await watchlist_tool.ainvoke({})


@pytest.mark.asyncio
async def test_watchlist_tool_rejects_unsupported_response_type():
    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(return_value=123)

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    with pytest.raises(RuntimeError, match="Unexpected MCP tool response"):
        await watchlist_tool.ainvoke({})


@pytest.mark.asyncio
async def test_watchlist_tool_propagates_mcp_exception():
    mcp_tool = MagicMock()
    mcp_tool.ainvoke = AsyncMock(
        side_effect=RuntimeError("MCP unavailable")
    )

    watchlist_tool = create_watchlist_tool(
        {"name": "John"},
        [],
        mcp_tool,
    )

    with pytest.raises(RuntimeError, match="MCP unavailable"):
        await watchlist_tool.ainvoke({})


# ---------------------------------------------------------------------
# Ollama agent loop
# ---------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ollama_loop_requires_mcp_tool():
    with pytest.raises(RuntimeError, match="MCP tool was not supplied"):
        await _run_ollama_loop_async(
            {"name": "John"},
            MagicMock(),
            [],
            None,
        )


@pytest.mark.asyncio
async def test_ollama_loop_returns_structured_decision(monkeypatch):
    party = {"name": "John", "country": "USA"}
    candidates = {"source": "postgres", "candidates": []}

    tool_message = ToolMessage(
        content=json.dumps(candidates),
        tool_call_id="call-1",
        name="search_watchlist",
    )

    fake_agent = MagicMock()
    fake_agent.ainvoke = AsyncMock(
        return_value={"messages": [tool_message]}
    )

    mock_create_agent = MagicMock(return_value=fake_agent)
    monkeypatch.setattr(agent_module, "create_agent", mock_create_agent)

    decision = ScreeningDecision(
        decision=Decision.CLEAR,
        entry_ids=[],
        reason="No candidates found",
    )

    fake_chain = MagicMock()
    fake_chain.ainvoke = AsyncMock(return_value=decision)

    mock_sequence = MagicMock(return_value=fake_chain)
    monkeypatch.setattr(agent_module, "RunnableSequence", mock_sequence)

    client = MagicMock()
    client.with_structured_output.return_value = MagicMock()

    calls = []

    result = await _run_ollama_loop_async(
        party,
        client,
        calls,
        MagicMock(),
    )

    assert result["decision"] == Decision.CLEAR.value
    assert result["entry_ids"] == []
    fake_agent.ainvoke.assert_awaited_once()
    fake_chain.ainvoke.assert_awaited_once()


@pytest.mark.asyncio
async def test_ollama_loop_rejects_missing_search_result(monkeypatch):
    fake_agent = MagicMock()
    fake_agent.ainvoke = AsyncMock(
        return_value={"messages": []}
    )

    monkeypatch.setattr(
        agent_module,
        "create_agent",
        MagicMock(return_value=fake_agent),
    )

    with pytest.raises(RuntimeError, match="Watchlist search was not performed"):
        await _run_ollama_loop_async(
            {"name": "John"},
            MagicMock(),
            [],
            MagicMock(),
        )


@pytest.mark.asyncio
async def test_ollama_loop_rejects_empty_search_result(monkeypatch):
    tool_message = ToolMessage(
        content="",
        tool_call_id="call-1",
        name="search_watchlist",
    )

    fake_agent = MagicMock()
    fake_agent.ainvoke = AsyncMock(
        return_value={"messages": [tool_message]}
    )

    monkeypatch.setattr(
        agent_module,
        "create_agent",
        MagicMock(return_value=fake_agent),
    )

    with pytest.raises(RuntimeError, match="Watchlist search was not performed"):
        await _run_ollama_loop_async(
            {"name": "John"},
            MagicMock(),
            [],
            MagicMock(),
        )


# ---------------------------------------------------------------------
# Demo provider decision rules
# ---------------------------------------------------------------------

def run_demo(monkeypatch, party, output):
    monkeypatch.setattr(
        agent_module,
        "run_tool",
        MagicMock(return_value=output),
    )

    return _run_demo_loop(party, [])


def test_demo_loop_returns_potential_match_when_search_fails(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {"error": "Database unavailable"},
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert result["entry_ids"] == []


@pytest.mark.parametrize("source", ["csv", "csv_fallback"])
def test_demo_loop_requires_review_for_csv_source(monkeypatch, source):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {"source": source, "candidates": []},
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert "manual review" in result["reason"]


def test_demo_loop_requires_review_for_unknown_source(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {"source": "unknown", "candidates": []},
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert "Unknown watchlist source" in result["reason"]


def test_demo_loop_clears_when_no_postgres_candidates(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {"source": "postgres", "candidates": []},
    )

    assert result["decision"] == Decision.CLEAR.value
    assert result["entry_ids"] == []


def test_demo_loop_rejects_invalid_candidate_data(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {
            "source": "postgres",
            "candidates": [{"entry_id": 1}],
        },
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert "Invalid candidate data" in result["reason"]


def test_demo_loop_identifies_likely_match(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John", "country": "USA"},
        {
            "source": "postgres",
            "candidates": [{
                "entry_id": 1001,
                "name_score": 95,
                "listed_country": "USA",
                "country_matches": True,
            }],
        },
    )

    assert result["decision"] == Decision.LIKELY_MATCH.value
    assert result["entry_ids"] == [1001]


def test_demo_loop_high_score_without_country_match_is_potential(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John", "country": "USA"},
        {
            "source": "postgres",
            "candidates": [{
                "entry_id": 1001,
                "name_score": 95,
                "listed_country": "India",
                "country_matches": False,
            }],
        },
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value


def test_demo_loop_high_score_with_unknown_country_is_potential(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {
            "source": "postgres",
            "candidates": [{
                "entry_id": 1001,
                "name_score": 95,
                "listed_country": "USA",
                "country_matches": True,
            }],
        },
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert "country status is unknown" in result["reason"]


def test_demo_loop_medium_score_is_potential_match(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {
            "source": "postgres",
            "candidates": [{
                "entry_id": 1001,
                "name_score": 80,
                "listed_country": "USA",
            }],
        },
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert result["entry_ids"] == [1001]


def test_demo_loop_low_score_is_clear(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {
            "source": "postgres",
            "candidates": [{
                "entry_id": 1001,
                "name_score": 50,
                "listed_country": "USA",
            }],
        },
    )

    assert result["decision"] == Decision.CLEAR.value
    assert result["entry_ids"] == []


def test_demo_loop_deduplicates_qualified_entry_ids(monkeypatch):
    result = run_demo(
        monkeypatch,
        {"name": "John"},
        {
            "source": "postgres",
            "candidates": [
                {"entry_id": 1001, "name_score": 95},
                {"entry_id": 1001, "name_score": 90},
                {"entry_id": 1002, "name_score": 80},
            ],
        },
    )

    assert result["entry_ids"] == [1001, 1002]


# ---------------------------------------------------------------------
# Deterministic guardrails
# ---------------------------------------------------------------------

def test_guardrails_escalate_when_no_search_was_performed():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [1001],
        "reason": "Model says clear",
    }

    guarded = _apply_guardrails(result, [])

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value
    assert guarded["entry_ids"] == []
    assert guarded["guardrail_applied"] is True


def test_guardrails_replace_invalid_model_decision():
    result = {
        "decision": "INVALID",
        "entry_ids": [],
        "reason": "Invalid decision",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": []})],
    )

    assert guarded["decision"] == Decision.CLEAR.value
    assert guarded["guardrail_applied"] is True


def test_guardrails_reject_invalid_search_response():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Clear",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"unexpected": "response"})],
    )

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value
    assert guarded["guardrail_applied"] is True


def test_guardrails_prevent_clear_for_csv_source():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "No matches",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "csv", "candidates": []})],
    )

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value


def test_guardrails_prevent_clear_for_csv_fallback():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "No matches",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "csv_fallback", "candidates": []})],
    )

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value


def test_guardrails_escalate_for_unknown_source():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Clear",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "unknown", "candidates": []})],
    )

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value


def test_guardrails_clear_valid_postgres_empty_candidates():
    result = {
        "decision": Decision.POTENTIAL_MATCH.value,
        "entry_ids": [],
        "reason": "Model recommends review",
    }

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": []})],
    )

    assert guarded["decision"] == Decision.CLEAR.value


def test_guardrails_reconcile_entry_ids_from_candidates():
    result = {
        "decision": Decision.POTENTIAL_MATCH.value,
        "entry_ids": [9999],
        "reason": "Possible match",
    }

    candidates = [
        {"entry_id": 1001, "name_score": 90},
        {"entry_id": 1002, "name_score": 60},
        {"entry_id": 1003, "name_score": 80},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["entry_ids"] == [1001, 1003]
    assert guarded["guardrail_applied"] is True


def test_guardrails_exclude_invalid_candidate_scores():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Clear",
    }

    candidates = [
        {"entry_id": 1001, "name_score": "invalid"},
        {"entry_id": 1002, "name_score": 120},
        {"entry_id": 1003, "name_score": -1},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["entry_ids"] == []
    assert guarded["decision"] == Decision.CLEAR.value


def test_guardrails_do_not_accept_boolean_entry_id():
    result = {
        "decision": Decision.POTENTIAL_MATCH.value,
        "entry_ids": [],
        "reason": "Review",
    }

    candidates = [
        {"entry_id": True, "name_score": 95},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["entry_ids"] == []


def test_guardrails_escalate_strong_candidate_from_clear():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "No match",
    }

    candidates = [
        {"entry_id": 1001, "name_score": 95},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value
    assert guarded["entry_ids"] == [1001]
    assert guarded["guardrail_applied"] is True


def test_guardrails_preserve_clear_when_only_weak_candidates_exist():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Weak candidate",
    }

    candidates = [
        {"entry_id": 1001, "name_score": 50},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["decision"] == Decision.CLEAR.value


def test_guardrails_ignore_non_dictionary_calls():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Clear",
    }

    guarded = _apply_guardrails(
        result,
        [
            "invalid call",
            search_call({"source": "postgres", "candidates": []}),
        ],
    )

    assert guarded["decision"] == Decision.CLEAR.value


def test_guardrails_handle_multiple_sources():
    result = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "Clear",
    }

    calls = [
        search_call({"source": "postgres", "candidates": []}),
        search_call({"source": "unknown", "candidates": []}, step=1),
    ]

    guarded = _apply_guardrails(result, calls)

    assert guarded["decision"] == Decision.POTENTIAL_MATCH.value


def test_guardrails_handle_invalid_entry_ids_field():
    result = {
        "decision": Decision.POTENTIAL_MATCH.value,
        "entry_ids": "not-a-list",
        "reason": "Review",
    }

    candidates = [
        {"entry_id": 1001, "name_score": 90},
    ]

    guarded = _apply_guardrails(
        result,
        [search_call({"source": "postgres", "candidates": candidates})],
    )

    assert guarded["entry_ids"] == [1001]


# ---------------------------------------------------------------------
# Public screening entry point
# ---------------------------------------------------------------------

@pytest.mark.asyncio
async def test_screen_party_success(monkeypatch):
    expected = {
        "decision": Decision.CLEAR.value,
        "entry_ids": [],
        "reason": "No candidates",
    }

    async def mock_run_loop(party, client, calls, provider, mcp_tool=None):
        calls.append(
            search_call({
                "source": "postgres",
                "candidates": [],
            })
        )
        return expected

    mock_loop = AsyncMock(side_effect=mock_run_loop)
    monkeypatch.setattr(agent_module, "_run_loop", mock_loop)

    party = {"name": "John", "country": "USA"}

    result = await screen_party(
        party,
        MagicMock(),
        MagicMock(),
        "OLLAMA",
    )

    assert result["party"] == party
    assert result["decision"] == Decision.CLEAR.value
    assert len(result["tool_calls"]) == 1


@pytest.mark.asyncio
async def test_screen_party_escalates_on_unexpected_exception(monkeypatch):
    mock_loop = AsyncMock(
        side_effect=RuntimeError("Agent failed")
    )
    monkeypatch.setattr(agent_module, "_run_loop", mock_loop)

    result = await screen_party(
        {"name": "John"},
        MagicMock(),
    )

    assert result["decision"] == Decision.POTENTIAL_MATCH.value
    assert result["entry_ids"] == []
    assert "RuntimeError" in result["reason"]
    assert result["guardrail_applied"] is True
