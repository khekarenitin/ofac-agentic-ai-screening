
import logging
import re
from datetime import datetime
from time import perf_counter

logger = logging.getLogger(__name__)

# Controlled normalization for common country / demonym variations.
COUNTRY_ALIASES = {
    "indian": "india",
    "syrian": "syria",
    "turkish": "turkey",
    "lebanese": "lebanon",
    "american": "united states",
    "us": "united states",
    "usa": "united states",
    "u s a": "united states",
    "british": "united kingdom",
    "uk": "united kingdom",
}


def _normalize(value):
    if value is None:
        return ""

    value = str(value).strip().lower()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    return COUNTRY_ALIASES.get(value, value)


def _extract_values(value):
    """Extract comparable values from strings, lists and OFAC attribute objects."""

    if value is None:
        return []

    if isinstance(value, str):
        return [value] if value.strip() else []

    if isinstance(value, (int, float)):
        return [str(value)]

    if isinstance(value, list):
        values = []
        for item in value:
            values.extend(_extract_values(item))
        return values

    if isinstance(value, dict):
        values = []

        # OFAC attributes can contain a display value and reference metadata.
        for key in (
            "value",
            "feature_value",
            "date",
            "country",
            "name",
            "iso_code",
        ):
            if value.get(key) not in (None, ""):
                values.extend(_extract_values(value[key]))

        return values

    return []


def _date_values(value):
    """Return parseable dates and whether any date is approximate or ranged."""

    dates = set()
    uncertain = False

    def visit(item):
        nonlocal uncertain

        if item is None:
            return

        if isinstance(item, list):
            for child in item:
                visit(child)
            return

        if isinstance(item, dict):
            if item.get("is_approximate") is True:
                uncertain = True

            if item.get("is_date_range") is True:
                uncertain = True

            for key in (
                "value",
                "feature_value",
                "date",
                "date_from",
                "date_to",
                "value_from_date_begin",
                "value_from_date_end",
            ):
                if item.get(key):
                    visit(item[key])
            return

        if isinstance(item, str):
            text = item.strip()

            formats = (
                "%Y-%m-%d",
                "%d %B %Y",
                "%d %b %Y",
                "%B %d, %Y",
                "%b %d, %Y",
            )

            for fmt in formats:
                try:
                    dates.add(datetime.strptime(text, fmt).date())
                    return
                except ValueError:
                    continue

    visit(value)
    return dates, uncertain


def _compare_values(payment_value, candidate_value, field):
    payment_values = {
        _normalize(value)
        for value in _extract_values(payment_value)
        if _normalize(value)
    }

    candidate_values = {
        _normalize(value)
        for value in _extract_values(candidate_value)
        if _normalize(value)
    }

    if not payment_values or not candidate_values:
        return {
            "status": "UNKNOWN",
            "payment_values": sorted(payment_values),
            "candidate_values": sorted(candidate_values),
        }

    if payment_values.intersection(candidate_values):
        status = "MATCH"

    elif field == "place_of_birth":
        # A broad place such as "India" can match "Mumbai, India".
        status = (
            "MATCH"
            if any(
                p == c or p in c.split() or c in p.split()
                for p in payment_values
                for c in candidate_values
            )
            else "MISMATCH"
        )

    else:
        status = "MISMATCH"

    return {
        "status": status,
        "payment_values": sorted(payment_values),
        "candidate_values": sorted(candidate_values),
    }


def _compare_date_of_birth(payment_value, candidate_value):
    payment_dates, payment_uncertain = _date_values(payment_value)
    candidate_dates, candidate_uncertain = _date_values(candidate_value)

    if not payment_dates or not candidate_dates:
        return {
            "status": "UNKNOWN",
            "payment_values": sorted(str(d) for d in payment_dates),
            "candidate_values": sorted(str(d) for d in candidate_dates),
        }

    if payment_dates.intersection(candidate_dates):
        status = "MATCH"
    elif payment_uncertain or candidate_uncertain:
        # Do not call an approximate or ranged date a definite mismatch.
        status = "UNKNOWN"
    else:
        status = "MISMATCH"

    return {
        "status": status,
        "payment_values": sorted(str(d) for d in payment_dates),
        "candidate_values": sorted(str(d) for d in candidate_dates),
    }


def _compare_type(payment_type, candidate_type):
    payment_type = _normalize(payment_type)
    candidate_type = _normalize(candidate_type)

    if not payment_type or not candidate_type:
        status = "UNKNOWN"
    elif payment_type == candidate_type:
        status = "MATCH"
    else:
        status = "MISMATCH"

    return {
        "status": status,
        "payment_values": [payment_type] if payment_type else [],
        "candidate_values": [candidate_type] if candidate_type else [],
    }

def assess_candidate(party, candidate):
    """Compare one payment party with one OFAC candidate."""

    attributes = candidate.get("attributes") or {}

    comparisons = {
        "type": _compare_type(
            party.get("type"),
            candidate.get("entity_type") or candidate.get("type"),
        ),
        "date_of_birth": _compare_date_of_birth(
            party.get("date_of_birth"),
            attributes.get("date_of_birth"),
        ),
        "place_of_birth": _compare_values(
            party.get("place_of_birth"),
            attributes.get("place_of_birth"),
            "place_of_birth",
        ),
        "nationality": _compare_values(
            party.get("nationality"),
            attributes.get("nationality"),
            "nationality",
        ),
        "citizenship": _compare_values(
            party.get("citizenship"),
            attributes.get("citizenship"),
            "citizenship",
        ),
    }

    statuses = [item["status"] for item in comparisons.values()]

    match_count = statuses.count("MATCH")
    mismatch_count = statuses.count("MISMATCH")
    unknown_count = statuses.count("UNKNOWN")

    try:
        fuzzy_score = float(candidate.get("name_score") or 0) / 100.0
    except (TypeError, ValueError):
        fuzzy_score = 0.0

    try:
        embedding_score = float(candidate.get("name_similarity") or 0)
    except (TypeError, ValueError):
        embedding_score = 0.0

    best_name_score = max(fuzzy_score, embedding_score)

    # Strong name evidence with sufficient attribute confirmation.
    if (
        best_name_score >= 0.90
        and match_count >= 2
        and mismatch_count == 0
    ):
        recommendation = "LIKELY_MATCH"

    # Strong name evidence without sufficient attribute confirmation.
    elif best_name_score >= 0.90:
        recommendation = "POTENTIAL_MATCH"

    # Moderate name evidence with no conflicting attributes.
    elif best_name_score >= 0.75 and mismatch_count == 0:
        recommendation = "POTENTIAL_MATCH"

    else:
        recommendation = "CLEAR"

    return {
        "recommendation": recommendation,
        "name_score": fuzzy_score * 100,
        "name_similarity": embedding_score,
        "best_name_score": best_name_score,
        "match_count": match_count,
        "mismatch_count": mismatch_count,
        "unknown_count": unknown_count,
        "fields": comparisons,
    }


def assess_candidates(party, search_output):
    """Add deterministic attribute assessments to PostgreSQL search results."""

    if not isinstance(search_output, dict):
        return search_output

    candidates = search_output.get("candidates")

    if not isinstance(candidates, list):
        return search_output

    start_time = perf_counter()

    assessed_count = 0
    match_count = 0
    mismatch_count = 0
    unknown_count = 0

    try:
        enriched_output = dict(search_output)
        enriched_candidates = []

        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue

            enriched_candidate = dict(candidate)

            assessment = assess_candidate(
                party,
                candidate,
            )

            enriched_candidate["attribute_assessment"] = assessment
            enriched_candidates.append(enriched_candidate)

            assessed_count += 1

            match_count += assessment["match_count"]
            mismatch_count += assessment["mismatch_count"]
            unknown_count += assessment["unknown_count"]

        enriched_output["candidates"] = enriched_candidates

        logger.info(
            "Attribute comparison completed. "
            "Candidates received=%d | Assessed=%d | "
            "MATCH=%d | MISMATCH=%d | UNKNOWN=%d | "
            "Duration=%.4fs",
            len(candidates),
            assessed_count,
            match_count,
            mismatch_count,
            unknown_count,
            perf_counter() - start_time,
        )

        return enriched_output

    except Exception:
        logger.exception(
            "Attribute comparison failed. Candidates received=%d",
            len(candidates),
        )
        raise

    finally:
        logger.debug(
            "Attribute assessment execution duration: %.4fs",
            perf_counter() - start_time,
        )

def apply_attribute_recommendation(result, calls):
    """Apply the strongest deterministic candidate recommendation."""

    recommendations = []

    for call in calls:
        if not isinstance(call, dict) or call.get("tool") != "search_watchlist":
            continue

        output = call.get("output") or {}
        for candidate in output.get("candidates", []):
            assessment = candidate.get("attribute_assessment") or {}
            recommendation = assessment.get("recommendation")

            if recommendation in ("LIKELY_MATCH", "POTENTIAL_MATCH"):
                recommendations.append(recommendation)

    if "LIKELY_MATCH" in recommendations:
        final_decision = "LIKELY_MATCH"
    elif "POTENTIAL_MATCH" in recommendations:
        final_decision = "POTENTIAL_MATCH"
    else:
        final_decision = "CLEAR"

    original_decision = result.get("decision")

    result["decision"] = final_decision

    if original_decision != final_decision:
        result["reason"] = (
            f"Deterministic attribute assessment set the decision to "
            f"{final_decision}. Model decision was {original_decision}. "
            f"Model reason: {result.get('reason', '')}"
        )

    logger.info(
        "Deterministic attribute recommendation applied. "
        "Model decision=%s | Final recommendation=%s",
        original_decision,
        final_decision,
    )
    return result
