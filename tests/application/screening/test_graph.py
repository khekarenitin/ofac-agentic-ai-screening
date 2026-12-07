
import asyncio

import pytest

from app.application.screening import graph as screening_graph


@pytest.mark.asyncio
async def test_payment_screening_graph_parallel_execution_and_aggregation(monkeypatch):
    completion_order = []

    async def mock_screen_party(party, client, mcp_tool):
        # Different delays make completion order differ from input order.
        delays = {
            "HIZBALLAH": 0.03,
            "Priya Sharma": 0.01,
            "Global Imports Inc": 0.02,
        }

        await asyncio.sleep(delays[party["name"]])
        completion_order.append(party["name"])

        decision = (
            "POTENTIAL_MATCH"
            if party["name"] == "HIZBALLAH"
            else "CLEAR"
        )

        return {
            "party": party,
            "decision": decision,
            "entry_ids": [],
            "tool_calls": [],
        }

    monkeypatch.setattr(
        screening_graph,
        "screen_party",
        mock_screen_party,
    )

    parties = [
        {"name": "HIZBALLAH"},
        {"name": "Priya Sharma"},
        {"name": "Global Imports Inc"},
    ]

    graph = screening_graph.build_payment_screening_graph(
        client=object(),
        mcp_tool=object(),
    )

    result = await graph.ainvoke({
        "payment": {
            "payment_id": "TEST-001",
            "parties": parties,
        }
    })

    # Verify parallel execution completed in a different order.
    assert completion_order == [
        "Priya Sharma",
        "Global Imports Inc",
        "HIZBALLAH",
    ]

    # Verify results retain the original payment party order.
    assert [
        item["party"]["name"]
        for item in result["party_results"]
    ] == [
        "HIZBALLAH",
        "Priya Sharma",
        "Global Imports Inc",
    ]

    # Verify worst-decision aggregation.
    assert result["overall_decision"] == "POTENTIAL_MATCH"

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payment",
    [
        {},
        {"parties": []},
        {"parties": None},
        {"parties": "invalid"},
        {"parties": ["HIZBALLAH"]},
        {"parties": [None]},
        {"parties": [{}]},
        {"parties": [{"role": "SENDER"}]},
        {"parties": [{"name": ""}]},
    ],
)
async def test_graph_rejects_invalid_party_lists(payment):
    graph = screening_graph.build_payment_screening_graph(
        client=object(),
        mcp_tool=object(),
    )

    with pytest.raises(ValueError):
        await graph.ainvoke({"payment": payment})