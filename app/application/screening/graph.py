
import logging
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.domain.screening.models import worst
from app.infrastructure.agent.agent import screen_party

logger = logging.getLogger(__name__)

class PaymentScreeningState(TypedDict, total=False):
    payment: dict
    indexed_party_results: Annotated[list[dict], add]
    party_results: list[dict]
    overall_decision: str

    # Individual parallel task inputs
    party: dict
    party_index: int


def build_payment_screening_graph(client, mcp_tool):

    def dispatch_parties(state: PaymentScreeningState):
        payment = state.get("payment") or {}
        parties = payment.get("parties")

        if not isinstance(parties, list) or not parties:
            raise ValueError(
                "Payment must contain at least one party for screening"
            )

        for index, party in enumerate(parties):
            if not isinstance(party, dict):
                raise ValueError(
                    f"Party at index {index} must be a dictionary"
                )

            name = party.get("name")

            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    f"Party at index {index} must have a non-empty name"
                )

        logger.info(
            "Dispatching payment parties for screening. Party count: %d",
            len(parties)
        )

        return [
            Send(
                "screen_party",
                {
                    "party": party,
                    "party_index": index
                }
            )
            for index, party in enumerate(parties)
        ]

    async def screen_party_node(state: PaymentScreeningState):
        result = await screen_party(
            state["party"],
            client,
            mcp_tool
        )

        return {
            "indexed_party_results": [{
                "party_index": state["party_index"],
                "result": result
            }]
        }

    def aggregate_results(state: PaymentScreeningState):
        indexed = sorted(
            state["indexed_party_results"],
            key=lambda item: item["party_index"]
        )

        results = [item["result"] for item in indexed]

        overall = worst(
            result["decision"] for result in results
        )

        logger.info(
            "Payment screening aggregation completed. "
            "Party count: %d | Overall decision: %s",
            len(results),
            overall.value
        )

        return {
            "party_results": results,
            "overall_decision": overall.value
        }

    builder = StateGraph(PaymentScreeningState)

    builder.add_node("screen_party", screen_party_node)
    builder.add_node("aggregate_results", aggregate_results)

    builder.add_conditional_edges(
        START,
        dispatch_parties,
        ["screen_party"]
    )
    builder.add_edge("screen_party", "aggregate_results")
    builder.add_edge("aggregate_results", END)

    return builder.compile()
