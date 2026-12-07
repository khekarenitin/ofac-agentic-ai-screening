"""Human review rules. Pure logic: validates a reviewer's action and updates the case.

The UI buttons (Approve / Reject / Escalate) call this through the API.
"""
from datetime import datetime, timezone

from app.infrastructure.config import config
from app.domain.screening.models import CaseStatus, Decision, ReviewAction


class ReviewError(Exception):
    """A review action was not allowed."""


def apply_review(case: dict, action, reviewer: str, reason: str) -> dict:
    action = ReviewAction(action)
    reviewer = (reviewer or "").strip()
    reason = (reason or "").strip()
    status = case["status"]

    if status not in (CaseStatus.PENDING_REVIEW.value, CaseStatus.ESCALATED.value):
        raise ReviewError(f"Case is {status}; it is not awaiting review.")
    if not reviewer:
        raise ReviewError("Reviewer identity is required.")
    if len(reason) < config.MIN_REASON_LENGTH:
        raise ReviewError(f"A reason of at least {config.MIN_REASON_LENGTH} characters is required.")

    escalated_by = next((r["reviewer"] for r in reversed(case["reviews"])
                         if r["action"] == ReviewAction.ESCALATE.value), None)

    if action == ReviewAction.ESCALATE and status == CaseStatus.ESCALATED.value:
        raise ReviewError("Case is already escalated.")

    if status == CaseStatus.ESCALATED.value and reviewer == escalated_by:
        raise ReviewError("Four-eyes rule: a second, different reviewer must decide an escalated case.")

    if (action == ReviewAction.APPROVE
            and case["overall_decision"] == Decision.LIKELY_MATCH.value
            and status != CaseStatus.ESCALATED.value):
        raise ReviewError("LIKELY_MATCH cannot be approved directly: escalate for a second reviewer.")

    new_status = {
        ReviewAction.APPROVE: CaseStatus.RELEASED,
        ReviewAction.REJECT: CaseStatus.REJECTED,
        ReviewAction.ESCALATE: CaseStatus.ESCALATED,
    }[action]

    now = datetime.now(timezone.utc).isoformat()
    case["reviews"].append({"action": action.value, "reviewer": reviewer,
                            "reason": reason, "timestamp": now})
    case["status"] = new_status.value
    case["updated_at"] = now
    return case
