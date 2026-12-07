
import pytest

from app.application.screening import service as service_module
from app.application.screening.audit import AuditLog
from app.application.screening.case_store import CaseStore
from app.application.screening.service import ScreeningService
from app.application.screening.review import ReviewError
from app.infrastructure.agent import agent as agent_module


class FakeGraph:
    """Returns a controlled screening result without running the real graph."""

    def __init__(self, decision):
        self.decision = decision
        self.invocation_count = 0

    async def ainvoke(self, inputs, config=None):
        self.invocation_count += 1

        parties = inputs["payment"]["parties"]

        results = [
            {
                "party": party,
                "decision": self.decision,
                "entry_ids": [],
                "reason": "Controlled test result",
                "tool_calls": [],
            }
            for party in parties
        ]

        return {
            "party_results": results,
            "overall_decision": self.decision,
        }


def payment(payment_id, name="Priya Sharma", country="India"):
    return {
        "payment_id": payment_id,
        "amount": 100,
        "currency": "USD",
        "parties": [
            {
                "role": "SENDER",
                "name": "Jane Roe",
                "country": "UK",
                "type": "individual",
            },
            {
                "role": "BENEFICIARY",
                "name": name,
                "country": country,
                "type": "individual",
            },
        ],
    }


@pytest.fixture
def make_service(tmp_path, monkeypatch):
    def factory(decision):
        graph = FakeGraph(decision)

        monkeypatch.setattr(
            service_module,
            "build_payment_screening_graph",
            lambda client, mcp_tool: graph,
        )

        store = CaseStore(tmp_path / "cases.json")
        audit = AuditLog(tmp_path / "audit.jsonl")

        service = ScreeningService(
            client=object(),
            store=store,
            audit=audit,
        )

        return service, graph, object()

    return factory


@pytest.mark.asyncio
async def test_clear_payment_proceeds(make_service):
    service, _, mcp_tool = make_service("CLEAR")

    case = await service.submit_payment(
        payment("P1"),
        mcp_tool,
    )

    assert case["status"] == "CLEARED"
    assert case["overall_decision"] == "CLEAR"


@pytest.mark.asyncio
async def test_match_puts_payment_on_hold(make_service):
    service, _, mcp_tool = make_service("POTENTIAL_MATCH")

    case = await service.submit_payment(
        payment("P2", "Victor Petrenko", "Russia"),
        mcp_tool,
    )

    assert case["status"] == "PENDING_REVIEW"
    assert case["overall_decision"] == "POTENTIAL_MATCH"


@pytest.mark.asyncio
async def test_resubmit_is_idempotent(make_service):
    service, graph, mcp_tool = make_service("POTENTIAL_MATCH")
    request = payment("P3", "Victor Petrenko", "Russia")

    first = await service.submit_payment(request, mcp_tool)
    second = await service.submit_payment(request, mcp_tool)

    assert first["case_id"] == second["case_id"]
    assert len(service.list_cases()) == 1
    assert graph.invocation_count == 1


@pytest.mark.asyncio
async def test_likely_match_cannot_be_approved_directly(make_service):
    service, _, mcp_tool = make_service("LIKELY_MATCH")

    case = await service.submit_payment(
        payment("P4", "Victor Petrenko", "Russia"),
        mcp_tool,
    )

    with pytest.raises(ReviewError):
        service.review(
            case["case_id"],
            "APPROVE",
            "alice",
            "Approving without escalation",
        )


@pytest.mark.asyncio
async def test_four_eyes_on_escalation(make_service):
    service, _, mcp_tool = make_service("LIKELY_MATCH")

    case = await service.submit_payment(
        payment("P5", "Victor Petrenko", "Russia"),
        mcp_tool,
    )

    service.review(
        case["case_id"],
        "ESCALATE",
        "alice",
        "Requires independent second review",
    )

    with pytest.raises(ReviewError):
        service.review(
            case["case_id"],
            "APPROVE",
            "alice",
            "Same reviewer attempting approval",
        )

    completed = service.review(
        case["case_id"],
        "APPROVE",
        "bob",
        "Independent reviewer verified the case",
    )

    assert completed["status"] == "RELEASED"


@pytest.mark.asyncio
async def test_reject_requires_reason(make_service):
    service, _, mcp_tool = make_service("POTENTIAL_MATCH")

    case = await service.submit_payment(
        payment("P6", "Severnaya Zvezda Trading", "Kazakhstan"),
        mcp_tool,
    )

    with pytest.raises(ReviewError):
        service.review(case["case_id"], "REJECT", "alice", "no")

    completed = service.review(
        case["case_id"],
        "REJECT",
        "alice",
        "Name matches a listed sanctions alias",
    )

    assert completed["status"] == "REJECTED"


@pytest.mark.asyncio
async def test_closed_case_cannot_be_reviewed_again(make_service):
    service, _, mcp_tool = make_service("POTENTIAL_MATCH")

    case = await service.submit_payment(
        payment("P7", "Victor Petrenko", "Russia"),
        mcp_tool,
    )

    service.review(
        case["case_id"],
        "REJECT",
        "alice",
        "Name matches a listed sanctions alias",
    )

    with pytest.raises(ReviewError):
        service.review(
            case["case_id"],
            "APPROVE",
            "bob",
            "Attempt to reopen a rejected case",
        )


@pytest.mark.asyncio
async def test_audit_records_screening_and_review(make_service):
    service, _, mcp_tool = make_service("POTENTIAL_MATCH")

    case = await service.submit_payment(
        payment("P8", "Victor Petrenko", "Russia"),
        mcp_tool,
    )

    service.review(
        case["case_id"],
        "REJECT",
        "alice",
        "Name matches a listed sanctions alias",
    )

    events = [
        event["event"]
        for event in service.audit.read_case(case["case_id"])
    ]

    assert events == ["SCREENING", "REVIEW"]


@pytest.mark.asyncio
async def test_validation_rejects_empty_parties(make_service):
    service, _, mcp_tool = make_service("CLEAR")

    with pytest.raises(ValueError):
        await service.submit_payment(
            {"payment_id": "P9", "parties": []},
            mcp_tool,
        )


@pytest.mark.asyncio
async def test_guardrail_overrides_clear_on_strong_candidate(monkeypatch):
    async def fake_run_loop(party, client, calls, provider, mcp_tool=None):
        calls.append({
            "step": 0,
            "tool": "search_watchlist",
            "input": {"name": party["name"]},
            "output": {
                "source": "postgres",
                "candidates": [
                    {"entry_id": 123, "name_score": 99.0}
                ],
            },
        })

        return {
            "decision": "CLEAR",
            "entry_ids": [123],
            "reason": "Model recommended clear",
        }

    monkeypatch.setattr(agent_module, "_run_loop", fake_run_loop)

    result = await agent_module.screen_party(
        {"name": "Test Entity"},
        client=object(),
        mcp_tool=object(),
    )

    assert result["decision"] == "POTENTIAL_MATCH"
    assert result["guardrail_applied"] is True


@pytest.mark.asyncio
async def test_guardrail_blocks_clear_without_watchlist_search(monkeypatch):
    async def fake_run_loop(party, client, calls, provider, mcp_tool=None):
        return {
            "decision": "CLEAR",
            "entry_ids": [],
            "reason": "Model skipped the search",
        }

    monkeypatch.setattr(agent_module, "_run_loop", fake_run_loop)

    result = await agent_module.screen_party(
        {"name": "Priya Sharma"},
        client=object(),
        mcp_tool=object(),
    )

    assert result["decision"] == "POTENTIAL_MATCH"
    assert result["guardrail_applied"] is True


@pytest.mark.asyncio
async def test_llm_failure_fails_safe(monkeypatch):
    async def failing_run_loop(party, client, calls, provider, mcp_tool=None):
        raise RuntimeError("Simulated model failure")

    monkeypatch.setattr(agent_module, "_run_loop", failing_run_loop)

    result = await agent_module.screen_party(
        {"name": "Priya Sharma"},
        client=object(),
        mcp_tool=object(),
    )

    assert result["decision"] == "POTENTIAL_MATCH"
    assert result["guardrail_applied"] is True
    assert "Screening error" in result["reason"]
