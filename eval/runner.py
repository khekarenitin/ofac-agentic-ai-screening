"""Run the OFAC screening graph against the LangSmith evaluation dataset."""

import asyncio
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

# Load environment before importing application configuration.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

from fastmcp.client.transports import StdioTransport
from langchain.mcp import MCPAdapter
from langsmith import Client, aevaluate

from app.application.screening.graph import build_payment_screening_graph
from app.infrastructure.agent.llm_client import get_client

logger = logging.getLogger(__name__)

DATASET_NAME = "OFAC Screening Evaluation"


def decision_correctness(inputs: dict, outputs: dict, reference_outputs: dict):
    """Compare the graph's final decision with the labelled decision."""

    expected = reference_outputs["expected_decision"]
    actual = outputs["actual_decision"]

    correct = expected == actual

    return {
        "key": "decision_correctness",
        "score": 1.0 if correct else 0.0,
        "comment": f"Expected: {expected}; actual: {actual}",
    }


def retrieval_recall(inputs: dict, outputs: dict, reference_outputs: dict):
    """Measure retrieval only when expected entity IDs are known."""

    expected_ids = reference_outputs.get("expected_entry_ids")

    if expected_ids is None:
        return {
            "key": "retrieval_recall",
            "value": "not_applicable",
            "comment": "Expected entity IDs have not been independently verified.",
        }

    expected = set(expected_ids)
    retrieved = set(outputs.get("retrieved_entry_ids", []))

    if not expected:
        score = 1.0 if not retrieved else 0.0
    else:
        score = len(expected.intersection(retrieved)) / len(expected)

    return {
        "key": "retrieval_recall",
        "score": score,
        "comment": (
            f"Expected IDs: {sorted(expected)}; "
            f"retrieved IDs: {sorted(retrieved)}"
        ),
    }


async def run_evaluations():
    client = Client()
    llm_client, mode = get_client()

    logger.info("Starting OFAC evaluation using %s", mode)

    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "app.interfaces.mcp.server"],
        cwd=str(PROJECT_ROOT),
    )

    async with MCPAdapter(transport) as adapter:
        mcp_tools = await adapter.list_tools()

        mcp_tool = next(
            (tool for tool in mcp_tools if tool.name == "search_watchlist"),
            None,
        )

        if mcp_tool is None:
            raise RuntimeError(
                "MCP server did not expose search_watchlist"
            )

        screening_graph = build_payment_screening_graph(
            llm_client,
            mcp_tool,
        )

        async def target(inputs: dict) -> dict:
            party = inputs["party"]

            payment_id = (
                    inputs.get("payment_id")
                    or inputs.get("case_id")
                    or f"EVAL-{party['role']}-{party['name']}"
            )

            graph_result = await screening_graph.ainvoke(
                {
                    "payment": {
                        "payment_id": payment_id,
                        "parties": [party],
                    }
                },
                config={
                    "configurable": {
                        "thread_id": payment_id,
                    }
                },
            )

            party_result = graph_result["party_results"][0]

            return {
                "actual_decision": party_result["decision"],
                "retrieved_entry_ids": party_result.get("entry_ids", []),
                "reason": party_result.get("reason", ""),
            }

        results = await aevaluate(
            target,
            data=DATASET_NAME,
            evaluators=[
                decision_correctness,
                retrieval_recall,
            ],
            client=client,
            experiment_prefix="OFAC LangGraph Evaluation",
            description=(
                "Evaluation of the OFAC LangGraph screening workflow "
                "against the labelled LangSmith dataset."
            ),
            max_concurrency=1,
        )

        logger.info("LangSmith evaluation completed.")
        logger.debug("Results: %s", results)

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    asyncio.run(run_evaluations())


if __name__ == "__main__":
    main()
