
"""The agent: runs the tool-calling loop for one party and applies guardrails."""

import asyncio
import json
import logging
from time import perf_counter

from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableSequence
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, ConfigDict, StrictInt

from app.domain.screening.attribute_comparator import (
    assess_candidates,
    apply_attribute_recommendation,
)
from app.domain.screening.models import Decision
from app.infrastructure.agent.prompts import (
    SCREENING_PROMPT,
    SCREENING_DECISION_PROMPT,
)
from app.infrastructure.agent.tools import run_tool
from app.infrastructure.config import config
from app.infrastructure.observability.tracing import get_meter

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)
meter = get_meter(__name__)

# -------------------------------------------------------------------------
# Party screening metrics
# -------------------------------------------------------------------------

party_screened_counter = meter.create_counter(
    name="ofac.parties.screened",
    description="Number of party screening executions completed",
    unit="1",
)

party_failed_counter = meter.create_counter(
    name="ofac.parties.failed",
    description="Number of party screening execution failures",
    unit="1",
)

party_screening_duration = meter.create_histogram(
    name="ofac.party.screening.duration",
    description="Duration of party screening including guardrails",
    unit="s",
)

llm_invocation_counter = meter.create_counter(
    name="ofac.llm.invocations",
    description="Number of LLM invocations",
    unit="1",
)

llm_failure_counter = meter.create_counter(
    name="ofac.llm.failures",
    description="Number of failed LLM invocations",
    unit="1",
)

llm_invocation_duration = meter.create_histogram(
    name="ofac.llm.invocation.duration",
    description="Duration of LLM invocations",
    unit="s",
)

mcp_search_counter = meter.create_counter(
    name="ofac.mcp.searches",
    description="Number of MCP watchlist searches",
    unit="1",
)

mcp_search_failure_counter = meter.create_counter(
    name="ofac.mcp.search.failures",
    description="Number of failed MCP watchlist searches",
    unit="1",
)

mcp_search_duration = meter.create_histogram(
    name="ofac.mcp.search.duration",
    description="Duration of MCP watchlist searches",
    unit="s",
)

mcp_candidate_count = meter.create_histogram(
    name="ofac.mcp.candidates",
    description="Number of candidates returned by MCP watchlist searches",
    unit="1",
)

class ScreeningDecision(BaseModel):
    """Structured screening recommendation returned by the agent."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision
    entry_ids: list[StrictInt]
    reason: str

def _record_span_error(span, exc: Exception) -> None:
    """Record an exception on the current OpenTelemetry span."""

    span.record_exception(exc)
    span.set_status(
        Status(
            StatusCode.ERROR,
            description=type(exc).__name__,
        )
    )

async def _run_loop(
    party: dict,
    client,
    calls: list,
    provider: str,
    mcp_tool=None,
) -> dict:
    """Route screening to the configured provider."""

    with tracer.start_as_current_span("agent.run") as span:
        span.set_attribute("agent.provider", provider.upper())

        logger.info(
            "event=agent.execution.started provider=%s",
            provider.upper(),
        )

        try:
            if provider.upper() == "OLLAMA":
                result = await _run_ollama_loop(
                    party, client, calls, mcp_tool
                )
            elif provider.upper() == "DEMO":
                result = _run_demo_loop(party, calls)
            else:
                raise ValueError(f"Unsupported provider: {provider}")

            logger.info(
                "event=agent.execution.completed provider=%s",
                provider.upper(),
            )

            return result

        except Exception as exc:
            _record_span_error(span, exc)

            logger.exception(
                "event=agent.execution.failed provider=%s",
                provider.upper(),
            )
            raise

def create_watchlist_tool(party, calls, mcp_tool):
    """Create a watchlist-search tool for the current party."""

    cached_output = None
    cache_lock = asyncio.Lock()
    party_role = party.get("role", "UNKNOWN")

    @tool("search_watchlist")
    async def search_watchlist_for_party() -> str:
        """Search the sanctions watchlist for the party currently being screened."""

        nonlocal cached_output

        with tracer.start_as_current_span(
            "mcp.watchlist_search"
        ) as span:

            span.set_attribute("party.role", str(party_role))

            async with cache_lock:

                if cached_output is not None:
                    logger.info(
                        "event=mcp.watchlist_search.cache_hit role=%s",
                        party_role,
                    )
                    return json.dumps(cached_output)

                logger.info(
                    "event=mcp.watchlist_search.started role=%s",
                    party_role,
                )

                start_time = perf_counter()

                try:
                    arguments = {
                        "name": party["name"],
                        "country": party.get("country", ""),
                    }

                    raw_result = await mcp_tool.ainvoke(arguments)

                    # Extract the JSON response from MCP text content.
                    if isinstance(raw_result, list):
                        text_blocks = [
                            item["text"]
                            for item in raw_result
                            if isinstance(item, dict)
                            and item.get("type") == "text"
                        ]

                        if not text_blocks:
                            raise RuntimeError(
                                "MCP returned no text content"
                            )

                        output = json.loads("\n".join(text_blocks))

                    elif isinstance(raw_result, str):
                        output = json.loads(raw_result)

                    elif isinstance(raw_result, dict):
                        output = raw_result

                    else:
                        raise RuntimeError(
                            "Unexpected MCP tool response format"
                        )

                    if (
                        isinstance(output, dict)
                        and isinstance(output.get("candidates"), list)
                    ):
                        output = assess_candidates(party, output)

                    cached_output = output

                    calls.append({
                        "step": len(calls),
                        "tool": "search_watchlist",
                        "input": arguments,
                        "output": output,
                    })

                    duration_ms = (
                        perf_counter() - start_time
                    ) * 1000

                    candidate_count = (
                        len(output.get("candidates", []))
                        if isinstance(output, dict)
                        else 0
                    )

                    source = (
                        output.get("source", "unknown")
                        if isinstance(output, dict)
                        else "unknown"
                    )

                    # Record successful MCP search metrics.
                    mcp_search_counter.add(
                        1,
                        {"source": str(source)},
                    )

                    mcp_search_duration.record(
                        duration_ms / 1000,
                        {"source": str(source)},
                    )

                    mcp_candidate_count.record(
                        candidate_count,
                        {"source": str(source)},
                    )

                    span.set_attribute(
                        "mcp.result.candidate_count",
                        candidate_count,
                    )
                    span.set_attribute(
                        "mcp.result.source",
                        str(source),
                    )

                    logger.info(
                        "event=mcp.watchlist_search.completed "
                        "role=%s source=%s candidate_count=%d "
                        "duration_ms=%.2f",
                        party_role,
                        source,
                        candidate_count,
                        duration_ms,
                    )

                    return json.dumps(output)

                except Exception as exc:
                    # Record failed MCP search metrics.
                    mcp_search_failure_counter.add(
                        1,
                        {"source": "unknown"},
                    )

                    _record_span_error(span, exc)

                    logger.exception(
                        "event=mcp.watchlist_search.failed role=%s",
                        party_role,
                    )
                    raise

    return search_watchlist_for_party

async def _run_ollama_loop(party, client, calls, mcp_tool):
    """Execute the Ollama-based screening loop."""

    return await _run_ollama_loop_async(
        party,
        client,
        calls,
        mcp_tool,
    )

async def _run_ollama_loop_async(party, client, calls, mcp_tool):
    """Run the LangChain agent and obtain a structured recommendation."""

    party_role = party.get("role", "UNKNOWN")

    if mcp_tool is None:
        raise RuntimeError("MCP tool was not supplied")

    # 1. Create the watchlist tool.
    with tracer.start_as_current_span(
        "agent.tool.initialize"
    ):
        logger.info(
            "event=agent.tool.initialize.started role=%s",
            party_role,
        )

        watchlist_tool = create_watchlist_tool(
            party,
            calls,
            mcp_tool,
        )

        logger.info(
            "event=agent.tool.initialize.completed role=%s",
            party_role,
        )

    # 2. Create the LangChain agent.
    with tracer.start_as_current_span(
        "agent.create"
    ) as span:

        span.set_attribute("agent.framework", "langchain")
        span.set_attribute("agent.provider", "ollama")

        logger.info(
            "event=agent.create.started role=%s",
            party_role,
        )

        agent = create_agent(
            model=client,
            tools=[watchlist_tool],
            system_prompt=SCREENING_PROMPT.format_messages()[0],
        )

        logger.info(
            "event=agent.create.completed role=%s",
            party_role,
        )

    # 3. Execute the agent.
    with tracer.start_as_current_span(
        "agent.invoke"
    ) as span:

        span.set_attribute("agent.framework", "langchain")
        span.set_attribute("llm.provider", "ollama")
        span.set_attribute("party.role", str(party_role))

        logger.info(
            "event=agent.invoke.started role=%s",
            party_role,
        )

        start_time = perf_counter()

        try:
            response = await agent.ainvoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": json.dumps(party),
                        }
                    ]
                },
                config={
                    "recursion_limit": config.MAX_STEPS * 2 + 1
                },
            )

            duration_ms = (
                perf_counter() - start_time
            ) * 1000

            llm_invocation_counter.add(
                1,
                {"operation": "agent"},
            )

            llm_invocation_duration.record(
                duration_ms / 1000,
                {"operation": "agent"},
            )

            logger.info(
                "event=agent.invoke.completed "
                "role=%s duration_ms=%.2f",
                party_role,
                duration_ms,
            )

        except Exception as exc:
            llm_failure_counter.add(
                1,
                {"operation": "agent"},
            )

            _record_span_error(span, exc)

            logger.exception(
                "event=agent.invoke.failed role=%s",
                party_role,
            )
            raise

    # 4. Extract the watchlist tool result.
    search_result = next(
        (
            message.content
            for message in response["messages"]
            if isinstance(message, ToolMessage)
            and message.name == "search_watchlist"
        ),
        None,
    )

    if not search_result:
        logger.error(
            "event=agent.watchlist_result.missing role=%s",
            party_role,
        )
        raise RuntimeError(
            "Watchlist search was not performed or returned no results"
        )

    candidates = json.loads(search_result)

    # 5. Create the structured-output model.
    with tracer.start_as_current_span(
        "agent.structured_output.initialize"
    ):
        logger.info(
            "event=agent.structured_output.initialize.started role=%s",
            party_role,
        )

        structured_model = client.with_structured_output(
            ScreeningDecision
        )

        screening_chain = RunnableSequence(
            SCREENING_DECISION_PROMPT,
            structured_model,
        )

        logger.info(
            "event=agent.structured_output.initialize.completed role=%s",
            party_role,
        )

    # 6. Ask the model for its structured recommendation.
    with tracer.start_as_current_span(
        "llm.structured_decision"
    ) as span:

        span.set_attribute("llm.provider", "ollama")
        span.set_attribute("party.role", str(party_role))

        logger.info(
            "event=llm.structured_decision.started role=%s",
            party_role,
        )

        start_time = perf_counter()

        try:
            decision = await screening_chain.ainvoke({
                "party": json.dumps(party),
                "watchlist_candidates": json.dumps(candidates),
            })

            duration_ms = (
                perf_counter() - start_time
            ) * 1000

            llm_invocation_counter.add(
                1,
                {"operation": "structured_decision"},
            )

            llm_invocation_duration.record(
                duration_ms / 1000,
                {"operation": "structured_decision"},
            )

            logger.info(
                "event=llm.structured_decision.completed "
                "role=%s duration_ms=%.2f",
                party_role,
                duration_ms,
            )

        except Exception as exc:
            llm_failure_counter.add(
                1,
                {"operation": "structured_decision"},
            )

            _record_span_error(span, exc)

            logger.exception(
                "event=llm.structured_decision.failed role=%s",
                party_role,
            )
            raise

    # 7. Convert the recommendation to a dictionary.
    result = decision.model_dump(mode="json")

    # 8. Apply the existing attribute recommendation logic.
    with tracer.start_as_current_span(
        "screening.attribute_recommendation"
    ):
        logger.info(
            "event=screening.attribute_recommendation.started role=%s",
            party_role,
        )

        result = apply_attribute_recommendation(
            result,
            calls,
        )

        logger.info(
            "event=screening.attribute_recommendation.completed "
            "role=%s decision=%s",
            party_role,
            result.get("decision"),
        )

    return result


def _run_demo_loop(party: dict, calls: list) -> dict:
    """Run the deterministic demo screening implementation."""

    arguments = {
        "name": party["name"],
        "country": party.get("country", ""),
    }

    output = run_tool("search_watchlist", arguments)

    calls.append({
        "step": 0,
        "tool": "search_watchlist",
        "input": arguments,
        "output": output,
    })

    # Fail safely if the watchlist search did not return valid data.
    if (
        not isinstance(output, dict)
        or not isinstance(output.get("candidates"), list)
    ):
        return {
            "decision": Decision.POTENTIAL_MATCH.value,
            "entry_ids": [],
            "reason": (
                "Watchlist search failed; "
                "escalating for manual review."
            ),
        }

    candidates = output["candidates"]
    source = output.get("source")

    # CSV data is not authoritative enough for automatic clearance.
    if source in ("csv", "csv_fallback"):
        return {
            "decision": Decision.POTENTIAL_MATCH.value,
            "entry_ids": [],
            "reason": (
                f"CSV watchlist used ({source}); "
                "manual review required."
            ),
        }

    # An unexpected source must also fail safely.
    if source != "postgres":
        return {
            "decision": Decision.POTENTIAL_MATCH.value,
            "entry_ids": [],
            "reason": (
                f"Unknown watchlist source ({source}); "
                "manual review required."
            ),
        }

    if not candidates:
        return {
            "decision": Decision.CLEAR.value,
            "entry_ids": [],
            "reason": "No watchlist candidates found.",
        }

    # Validate and rank candidates.
    try:
        ranked = sorted(
            candidates,
            key=lambda candidate: float(candidate["name_score"]),
            reverse=True,
        )
    except (KeyError, TypeError, ValueError):
        return {
            "decision": Decision.POTENTIAL_MATCH.value,
            "entry_ids": [],
            "reason": (
                "Invalid candidate data; "
                "escalating for manual review."
            ),
        }

    top = ranked[0]
    top_score = float(top["name_score"])

    # Collect relevant candidate IDs without duplicates.
    entry_ids = list(dict.fromkeys(
        candidate["entry_id"]
        for candidate in ranked
        if float(candidate["name_score"]) >= 75
        and candidate.get("entry_id") is not None
    ))

    party_country = (party.get("country") or "").strip()
    listed_country = (top.get("listed_country") or "").strip()

    # Missing country information is UNKNOWN, not a mismatch.
    if not party_country or not listed_country:
        country_status = "unknown"
    elif top.get("country_matches") is True:
        country_status = "match"
    else:
        country_status = "mismatch"

    # Decision rules are controlled by Python, not the LLM.
    if top_score >= 90 and country_status == "match":
        decision = Decision.LIKELY_MATCH
        reason = (
            f"High name similarity ({top_score:.2f}%) "
            "and country agrees."
        )
    elif top_score >= 90:
        decision = Decision.POTENTIAL_MATCH
        reason = (
            f"High name similarity ({top_score:.2f}%), "
            f"but country status is {country_status}; "
            "manual review required."
        )
    elif top_score >= 75:
        decision = Decision.POTENTIAL_MATCH
        reason = (
            f"Name similarity is {top_score:.2f}%; "
            "manual review required."
        )
    else:
        decision = Decision.CLEAR
        reason = (
            f"Highest name similarity is only {top_score:.2f}%; "
            "below the configured review threshold."
        )

    return {
        "decision": decision.value,
        "entry_ids": entry_ids,
        "reason": reason,
    }


def _apply_guardrails(result: dict, calls: list) -> dict:
    """Apply deterministic screening safeguards outside the LLM."""

    notes = []
    guardrail_applied = False

    # 1. Validate the model's decision.
    try:
        decision = Decision(result.get("decision"))
    except (ValueError, TypeError):
        decision = Decision.POTENTIAL_MATCH
        notes.append(
            "Invalid model decision; manual review required."
        )
        guardrail_applied = True

    # 2. Locate watchlist search calls.
    search_calls = [
        call
        for call in calls
        if isinstance(call, dict)
        and call.get("tool") == "search_watchlist"
    ]

    if not search_calls:
        decision = Decision.POTENTIAL_MATCH
        notes.append(
            "No watchlist search performed; manual review required."
        )
        guardrail_applied = True

        result["decision"] = decision.value
        result["entry_ids"] = []
        result["reason"] = (
            "[guardrail] "
            + " ".join(notes)
            + f" Model reason: {result.get('reason', '')}"
        )
        result["guardrail_applied"] = guardrail_applied
        return result

    # 3. Validate watchlist responses and collect candidates.
    candidates = []
    sources = set()
    invalid_search_result = False
    valid_search_calls = []

    for call in search_calls:
        output = call.get("output")

        if (
            not isinstance(output, dict)
            or not isinstance(output.get("source"), str)
            or not isinstance(output.get("candidates"), list)
        ):
            invalid_search_result = True

            logger.warning(
                "Ignoring invalid search_watchlist response "
                "at step %s",
                call.get("step"),
            )
            continue

        valid_search_calls.append(call)
        sources.add(output["source"])

        candidates.extend(
            candidate
            for candidate in output["candidates"]
            if isinstance(candidate, dict)
        )

    if not valid_search_calls:
        invalid_search_result = True

    # 4. Fail safely if the watchlist response is invalid.
    if invalid_search_result:
        decision = Decision.POTENTIAL_MATCH
        notes.append(
            "Invalid watchlist response; manual review required."
        )
        guardrail_applied = True

    # 5. CSV and fallback data cannot authorize automatic clearance.
    if sources.intersection({"csv", "csv_fallback"}):
        if decision == Decision.CLEAR:
            decision = Decision.POTENTIAL_MATCH
            notes.append(
                "CSV watchlist used; automatic CLEAR is not allowed."
            )
            guardrail_applied = True

    # 6. Unknown or mixed data sources must fail safely.
    elif sources != {"postgres"}:
        decision = Decision.POTENTIAL_MATCH
        notes.append(
            f"Untrusted or unknown watchlist source {sources}; "
            "manual review required."
        )
        guardrail_applied = True

    # 7. A valid PostgreSQL search with no candidates can be cleared
    # only when screening execution itself succeeded.
    elif not candidates and not invalid_search_result:

        if result.get("_screening_execution_failed"):
            decision = Decision.POTENTIAL_MATCH
            notes.append(
                "Screening execution failed; automatic CLEAR is not allowed."
            )
            guardrail_applied = True

        else:
            if decision != Decision.CLEAR:
                notes.append(
                    "No PostgreSQL watchlist candidates were found."
                )
                guardrail_applied = True

            decision = Decision.CLEAR

    # 8. Validate candidate scores and derive entry IDs from tool results.
    valid_candidates = []

    for candidate in candidates:
        try:
            score = float(candidate.get("name_score"))
        except (TypeError, ValueError):
            continue

        if 0 <= score <= 100:
            valid_candidates.append((candidate, score))

    qualified_entry_ids = list(dict.fromkeys(
        candidate["entry_id"]
        for candidate, score in valid_candidates
        if score >= 75
        and isinstance(candidate.get("entry_id"), int)
        and not isinstance(candidate.get("entry_id"), bool)
    ))

    # Never trust IDs invented or returned incorrectly by the LLM.
    model_entry_ids = result.get("entry_ids", [])

    if not isinstance(model_entry_ids, list):
        model_entry_ids = []

    if model_entry_ids != qualified_entry_ids:
        notes.append(
            "Entry IDs reconciled against PostgreSQL candidate results."
        )
        guardrail_applied = True

    result["entry_ids"] = qualified_entry_ids

    # 9. Strong name matches must never be automatically cleared.
    strong_candidates = [
        (candidate, score)
        for candidate, score in valid_candidates
        if score >= config.FORCE_REVIEW_SCORE
    ]

    if strong_candidates and decision == Decision.CLEAR:
        decision = Decision.POTENTIAL_MATCH
        notes.append(
            "Strong candidate found with name score >= "
            f"{config.FORCE_REVIEW_SCORE}; manual review required."
        )
        guardrail_applied = True

    # 10. Preserve the final decision and audit reason.
    if notes:
        original_reason = result.get("reason", "")
        result["reason"] = (
            "[guardrail] "
            + " ".join(notes)
            + f" Model reason: {original_reason}"
        )

    result["decision"] = decision.value
    result["guardrail_applied"] = guardrail_applied
    result.setdefault("reason", "")

    return result


async def screen_party(
    party: dict,
    client,
    mcp_tool=None,
    provider: str = "OLLAMA",
) -> dict:
    """Screen one party and apply deterministic guardrails."""

    calls = []
    party_role = party.get("role", "UNKNOWN")

    with tracer.start_as_current_span(
        "screening.party"
    ) as span:

        span.set_attribute("party.role", str(party_role))
        span.set_attribute("agent.provider", provider.upper())

        logger.info(
            "event=party.screening.started role=%s provider=%s",
            party_role,
            provider.upper(),
        )

        start_time = perf_counter()

        try:
            result = await _run_loop(
                party,
                client,
                calls,
                provider,
                mcp_tool,
            )

        except Exception as exc:
            _record_span_error(span, exc)

            # Record the failed party execution.
            party_failed_counter.add(
                1,
                {
                    "role": party_role,
                    "provider": provider.upper(),
                },
            )

            logger.exception(
                "event=party.screening.failed role=%s",
                party_role,
            )

            result = {
                "decision": Decision.POTENTIAL_MATCH.value,
                "entry_ids": [],
                "reason": (
                    f"Screening error ({type(exc).__name__}); "
                    "escalated for manual review."
                ),
                "_screening_execution_failed": True,
            }

        # Apply the existing deterministic Python guardrails.
        with tracer.start_as_current_span(
            "screening.guardrails"
        ) as guardrail_span:

            logger.info(
                "event=screening.guardrails.started role=%s",
                party_role,
            )

            try:
                result = _apply_guardrails(result, calls)
                result.pop("_screening_execution_failed", None)

                guardrail_span.set_attribute(
                    "screening.decision",
                    result.get("decision", "UNKNOWN"),
                )
                guardrail_span.set_attribute(
                    "screening.guardrail_applied",
                    bool(result.get("guardrail_applied", False)),
                )

                logger.info(
                    "event=screening.guardrails.completed "
                    "role=%s decision=%s guardrail_applied=%s",
                    party_role,
                    result.get("decision"),
                    result.get("guardrail_applied", False),
                )

            except Exception as exc:
                _record_span_error(guardrail_span, exc)
                raise

        duration_ms = (perf_counter() - start_time) * 1000
        duration_seconds = duration_ms / 1000

        # Record completed party screening metrics.
        party_screened_counter.add(
            1,
            {
                "role": party_role,
                "provider": provider.upper(),
                "decision": result.get("decision", "UNKNOWN"),
            },
        )

        party_screening_duration.record(
            duration_seconds,
            {
                "role": party_role,
                "provider": provider.upper(),
            },
        )

        span.set_attribute(
            "screening.decision",
            result.get("decision", "UNKNOWN"),
        )

        logger.info(
            "event=party.screening.completed "
            "role=%s decision=%s duration_ms=%.2f",
            party_role,
            result.get("decision"),
            duration_ms,
        )

        return {
            "party": party,
            **result,
            "tool_calls": calls,
        }
