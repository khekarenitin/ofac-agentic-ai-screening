
"""
Orchestration: ties screening, case storage, review and audit together.

submit_payment -> screens every party -> CLEARED or PENDING_REVIEW (payment on hold)
review         -> reviewer decision -> RELEASED / REJECTED / ESCALATED
"""

import logging
import uuid
from datetime import datetime, timezone
from time import perf_counter

from app.domain.screening.models import CaseStatus, Decision, worst
from app.infrastructure.agent.llm_client import get_client
from app.infrastructure.config import config
from app.infrastructure.observability.tracing import get_tracer, get_meter

from .audit import AuditLog
from .case_store import CaseStore
from .review import apply_review
from .graph import build_payment_screening_graph


tracer = get_tracer(__name__)
meter = get_meter(__name__)

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------------
# Payment metrics
# -------------------------------------------------------------------------

payment_screened_counter = meter.create_counter(
    name="ofac.payments.screened",
    description="Number of successfully screened payments",
    unit="1",
)

payment_failed_counter = meter.create_counter(
    name="ofac.payments.failed",
    description="Number of failed payment screening submissions",
    unit="1",
)

payment_screening_duration = meter.create_histogram(
    name="ofac.payment.screening.duration",
    description="Duration of payment screening",
    unit="s",
)


class ScreeningService:

    def __init__(self, client=None, store=None, audit=None):
        self.client = client if client is not None else get_client()[0]
        self.store = store or CaseStore(config.CASES_PATH)
        self.audit = audit or AuditLog(config.AUDIT_PATH)

        self.screening_graph = None
        self.graph_mcp_tool = None

    # ---- validation -------------------------------------------------------

    @staticmethod
    def _validate(payment: dict):
        logger.info("Validating %s...", payment.get("payment_id"))

        if not payment.get("payment_id"):
            raise ValueError("payment_id is required")

        parties = payment.get("parties") or []

        if not parties:
            raise ValueError("at least one party is required")

        for p in parties:
            if not (p.get("name") or "").strip():
                raise ValueError("every party needs a name")

    # ---- screening --------------------------------------------------------

    async def submit_payment(self, payment: dict, mcp_tool) -> dict:

        # Root span: covers the complete payment submission lifecycle.
        with tracer.start_as_current_span("payment.submit"):

            screening_started_at = None

            try:
                logger.info("event=payment.submitted")

                # 1. Payment validation
                with tracer.start_as_current_span("payment.validation"):
                    logger.info("event=payment.validation.started")

                    self._validate(payment)

                    logger.info("event=payment.validation.completed")

                # 2. Idempotency check
                with tracer.start_as_current_span("payment.idempotency_check"):
                    existing = self.store.get_by_payment(payment["payment_id"])

                    if existing:
                        logger.info("event=payment.idempotency.existing_case_found")
                        return existing

                    logger.info("event=payment.idempotency.check_passed")

                # Start measuring the actual screening lifecycle.
                screening_started_at = perf_counter()

                logger.info("event=screening.started")

                # 3. Build the LangGraph workflow when required
                if (
                    self.screening_graph is None
                    or self.graph_mcp_tool is not mcp_tool
                ):
                    with tracer.start_as_current_span("screening.graph.initialize"):
                        logger.info("event=screening.graph.creation.started")

                        self.screening_graph = build_payment_screening_graph(
                            self.client,
                            mcp_tool
                        )
                        self.graph_mcp_tool = mcp_tool

                        logger.info("event=screening.graph.creation.completed")
                else:
                    logger.info("event=screening.graph.reused")

                # 4. Execute LangGraph
                with tracer.start_as_current_span("payment.screening") as span:
                    span.set_attribute("workflow.name", "payment_screening")
                    span.set_attribute("workflow.engine", "langgraph")

                    logger.info("event=screening.workflow.started")

                    graph_result = await self.screening_graph.ainvoke(
                        {
                            "payment": payment
                        },
                        config={
                            "configurable": {
                                "thread_id": payment["payment_id"]
                            }
                        }
                    )

                    logger.info("event=screening.workflow.completed")

                # 5. Determine final screening outcome
                with tracer.start_as_current_span("screening.decision"):

                    party_results = graph_result["party_results"]
                    overall = Decision(graph_result["overall_decision"])

                    status = (
                        CaseStatus.CLEARED
                        if overall == Decision.CLEAR
                        else CaseStatus.PENDING_REVIEW
                    )

                    logger.info(
                        "event=screening.decision.completed "
                        "decision=%s status=%s party_count=%d",
                        overall.value,
                        status.value,
                        len(party_results)
                    )

                # 6. Create and persist the case
                now = datetime.now(timezone.utc).isoformat()

                case = {
                    "case_id": f"CASE-{uuid.uuid4().hex[:8].upper()}",
                    "payment": payment,
                    "overall_decision": overall.value,
                    "status": status.value,
                    "party_results": party_results,
                    "reviews": [],
                    "created_at": now,
                    "updated_at": now,
                }

                with tracer.start_as_current_span("case.persist"):
                    self.store.save(case)
                    logger.info("event=case.persisted")

                # 7. Record audit
                with tracer.start_as_current_span("audit.record"):

                    self.audit.log("SCREENING", case["case_id"], {
                        "payment_id": payment["payment_id"],
                        "model": config.MODEL,
                        "overall_decision": case["overall_decision"],
                        "status": case["status"],
                        "party_results": party_results,
                    })

                    logger.info("event=audit.recorded")

                # 8. Record successful payment metrics
                duration = perf_counter() - screening_started_at

                payment_screened_counter.add(
                    1,
                    {
                        "decision": overall.value,
                        "status": status.value,
                    },
                )

                payment_screening_duration.record(
                    duration,
                    {
                        "decision": overall.value,
                        "status": status.value,
                    },
                )

                logger.info(
                    "event=payment.metrics.recorded duration_seconds=%.3f",
                    duration,
                )

                logger.info("event=payment.submission.completed")

                return case

            except Exception:
                # Record failed payment submission.
                payment_failed_counter.add(1)

                if screening_started_at is not None:
                    payment_screening_duration.record(
                        perf_counter() - screening_started_at
                    )

                logger.exception("event=payment.submission.failed")
                raise

    # ---- human review -----------------------------------------------------

    def review(self, case_id: str, action, reviewer: str, reason: str) -> dict:
        with self.store.lock:  # read-modify-write must be atomic
            case = self.store.get(case_id)

            if case is None:
                raise KeyError(case_id)

            case = apply_review(case, action, reviewer, reason)
            self.store.save(case)

        last = case["reviews"][-1]

        self.audit.log("REVIEW", case_id, {
            "payment_id": case["payment"]["payment_id"],
            "action": last["action"],
            "reviewer": last["reviewer"],
            "reason": last["reason"],
            "new_status": case["status"],
        })

        return case

    # ---- queries ---------------------------------------------------------

    def get_case(self, case_id: str):
        return self.store.get(case_id)

    def list_cases(self, status=None):
        return self.store.list(status)
