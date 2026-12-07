
"""
Runs the complete OFAC screening flow in the terminal.

Run:
    python demo_cli.py

Flow:
    Screening -> Payment hold -> Reviewer actions -> Audit trail
"""
import asyncio
import json
import sys
import logging
from pathlib import Path
import uuid

from app.infrastructure.observability.context import correlation_id
from fastmcp.client.transports import StdioTransport
from langchain.mcp import MCPAdapter
from psycopg import OperationalError, InterfaceError
from psycopg_pool import PoolTimeout

from app.application.screening.audit import AuditLog
from app.application.screening.case_store import CaseStore
from app.application.screening.review import ReviewError
from app.application.screening.service import ScreeningService
from app.infrastructure.agent.llm_client import describe_mode, get_client
from app.infrastructure.config import config
from app.infrastructure.config.logging_config import configure_logging
from app.infrastructure.database.connection import db_manager
from app.infrastructure.config.logging_config import configure_logging
from app.infrastructure.observability.tracing import (
    configure_tracing,
    configure_metrics,
)

logger = logging.getLogger(__name__)

DEMO_CASES = config.DATA_DIR / "demo_cases.json"
DEMO_AUDIT = config.DATA_DIR / "demo_audit.jsonl"

# Select the test scenario and watchlist backend here.
DEMO_SCENARIO = "postgres_test"  # "demo_test" or "postgres_test"
WATCHLIST_BACKEND = "postgres"   # "postgres" or "csv"

def banner(text):
    logger.info("\n%s\n%s\n%s", "=" * 70, text, "=" * 70)


def try_review(service, case_id, action, reviewer, reason):
    try:
        case = service.review(case_id, action, reviewer, reason)
        logger.info(
            "OK   %-8s by %-8s -> status %s",
            action,
            reviewer,
            case["status"]
        )
    except ReviewError as exc:
        logger.warning(
            "BLOCKED %-8s by %-8s -> %s",
            action,
            reviewer,
            exc
        )


def initialize_watchlist_database() -> bool:
    """
    Initialize PostgreSQL connection pool.

    Returns:
        True  - PostgreSQL pool initialized.
        False - PostgreSQL not required or CSV fallback will be used.
    """

    backend = config.WATCHLIST_BACKEND.lower()

    if backend == "csv":
        logger.info( "CSV watchlist configured. PostgreSQL pool not required.")
        return False

    if backend != "postgres":
        raise ValueError(
            f"Unsupported WATCHLIST_BACKEND: {backend}"
        )

    try:
        db_manager.open_pool()

        logger.info("PostgreSQL connection pool initialized.")
        return True

    except (OperationalError, InterfaceError, PoolTimeout):

        if not config.WATCHLIST_FALLBACK_TO_CSV:
            logger.exception(
                "PostgreSQL unavailable and CSV fallback is disabled."
            )
            raise

        logger.warning(
            "PostgreSQL unavailable. Continuing with CSV fallback.",
            exc_info=True
        )

        return False


async def screen_payments(service, payments):
    project_root = Path(__file__).resolve().parent

    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "app.interfaces.mcp.server"],
        cwd=str(project_root)
    )

    async with MCPAdapter(transport) as adapter:
        # Discover MCP tools only once
        mcp_tools = await adapter.list_tools()

        mcp_tool = next(
            (item for item in mcp_tools if item.name == "search_watchlist"),
            None
        )

        if mcp_tool is None:
            raise RuntimeError(
                "MCP server did not expose search_watchlist"
            )

        cases = {}

        for payment in payments:
            # Generate a unique correlation ID for this payment
            payment_correlation_id = uuid.uuid4().hex

            # Set the correlation context for this payment
            token = correlation_id.set(payment_correlation_id)

            try:
                logger.info("Processing %s...", payment["payment_id"])

                case = await service.submit_payment(payment, mcp_tool)
                cases[payment["payment_id"]] = case["case_id"]

                action = (
                    "proceed"
                    if case["status"] == "CLEARED"
                    else "HOLD for review"
                )
                logger.info(
                    "%s  %s  %-16s %-15s -> %s",
                    payment["payment_id"],
                    case["case_id"],
                    case["overall_decision"],
                    case["status"],
                    action
                )

                for result in case["party_results"]:
                    logger.info(
                        "     %-12s %-28s %s",
                        result["party"]["role"],
                        result["party"]["name"],
                        result["decision"]
                    )
            finally:
                # Restore the previous context
                correlation_id.reset(token)

        return cases

def main():
    config.DEMO_SCENARIO = DEMO_SCENARIO
    config.WATCHLIST_BACKEND = WATCHLIST_BACKEND

    pool_opened = False

    try:
        # --------------------------------------------------
        # 1. Initialize watchlist database
        # --------------------------------------------------
        pool_opened = initialize_watchlist_database()

        # --------------------------------------------------
        # 2. Start fresh for every demo run
        # --------------------------------------------------
        for path in (DEMO_CASES, DEMO_AUDIT):
            Path(path).unlink(missing_ok=True)

        # --------------------------------------------------
        # 3. Initialize LLM and screening service
        # --------------------------------------------------
        client, mode = get_client()

        logger.info("%s", describe_mode(mode))

        service = ScreeningService(
            client=client,
            store=CaseStore(DEMO_CASES),
            audit=AuditLog(DEMO_AUDIT)
        )

        # --------------------------------------------------
        # 4. Load payments from selected test scenario
        # --------------------------------------------------
        payments = load_test_payments()

        # --------------------------------------------------
        # 5. Screen payments using one shared MCP adapter
        # --------------------------------------------------
        banner("1. SCREEN PAYMENTS")

        cases = asyncio.run(
            screen_payments(service, payments)
        )

        # --------------------------------------------------
        # 6. Review queue
        # --------------------------------------------------
        banner("2. REVIEW QUEUE (payments on hold)")

        for case in service.list_cases("PENDING_REVIEW"):
            logger.info(
                "%s  %s  %s",
                case["case_id"],
                case["payment"]["payment_id"],
                case["overall_decision"]
            )

        # --------------------------------------------------
        # 7. Reviewer actions
        # --------------------------------------------------
        banner("3. REVIEWER ACTIONS (the UI buttons)")

        likely = None
        potential = None

        for case in service.list_cases("PENDING_REVIEW"):
            if case["overall_decision"] == "LIKELY_MATCH":
                likely = case["case_id"]
            elif case["overall_decision"] == "POTENTIAL_MATCH":
                potential = case["case_id"]

        if likely:
            logger.info("%s (LIKELY_MATCH):", likely)

            try_review(
                service, likely, "APPROVE", "alice",
                "Looks fine to me, approving now."
            )
            try_review(
                service, likely, "ESCALATE", "alice",
                "High score and country agrees; second look needed."
            )
            try_review(
                service, likely, "APPROVE", "alice",
                "Approving my own escalation, why not."
            )
            try_review(
                service, likely, "REJECT", "bob",
                "Confirmed match to listed individual; stop payment."
            )

        if potential:
            logger.info("%s (POTENTIAL_MATCH):", potential)

            try_review(
                service, potential, "APPROVE", "alice",
                "Different country and entity type verified; false positive."
            )

        # --------------------------------------------------
        # 8. Audit trail
        # --------------------------------------------------
        audit_case = likely or potential

        if audit_case:
            banner("4. AUDIT TRAIL for " + audit_case)

            for event in service.audit.read_case(audit_case):
                keep = {
                    key: event[key]
                    for key in (
                        "timestamp",
                        "event",
                        "action",
                        "reviewer",
                        "reason",
                        "new_status",
                        "overall_decision",
                        "status"
                    )
                    if key in event
                }
                logger.debug("%s", json.dumps(keep))
        else:
            banner("4. AUDIT TRAIL")
            logger.info(
                "No pending-review case available for audit display."
            )

        logger.info(
            "Full files written to:\n  %s\n  %s",
            DEMO_CASES,
            DEMO_AUDIT
        )

    finally:
        # --------------------------------------------------
        # 9. Always close PostgreSQL connection pool
        # --------------------------------------------------
        if pool_opened:
            db_manager.close_pool()
            logger.info("PostgreSQL connection pool closed.")

def load_test_payments():
    scenario = config.DEMO_SCENARIO

    file_path = config.DEMO_PAYMENT_FILES.get(scenario)

    if file_path is None:
        raise ValueError(f"Unknown demo scenario: {scenario}")

    if not file_path.exists():
        raise FileNotFoundError(
            f"Test payment file not found: {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    payments = data.get("payments")

    if not isinstance(payments, list) or not payments:
        raise ValueError(
            f"No payments found in test file: {file_path}"
        )

    logger.info(
        "Loaded %s payments from scenario '%s'",
        len(payments),
        scenario
    )

    return payments

if __name__ == "__main__":
    configure_logging()
    configure_tracing()
    configure_metrics()
    sys.exit(main())
