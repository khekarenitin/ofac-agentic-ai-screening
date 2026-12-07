"""Shared enums and small helpers (no business logic here)."""
from enum import Enum


class Decision(str, Enum):
    CLEAR = "CLEAR"
    POTENTIAL_MATCH = "POTENTIAL_MATCH"
    LIKELY_MATCH = "LIKELY_MATCH"


class CaseStatus(str, Enum):
    CLEARED = "CLEARED"                # screening clear -> payment may proceed
    PENDING_REVIEW = "PENDING_REVIEW"  # payment on hold, waiting for a human
    ESCALATED = "ESCALATED"            # needs a second reviewer
    RELEASED = "RELEASED"              # reviewer approved -> payment proceeds
    REJECTED = "REJECTED"              # reviewer rejected -> payment stopped


class ReviewAction(str, Enum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    ESCALATE = "ESCALATE"


SEVERITY = {Decision.CLEAR: 0, Decision.POTENTIAL_MATCH: 1, Decision.LIKELY_MATCH: 2}


def worst(decisions) -> Decision:
    """Overall result of a payment = the most severe result across its parties."""
    decisions = [Decision(d) for d in decisions]
    return max(decisions, key=lambda d: SEVERITY[d]) if decisions else Decision.CLEAR
