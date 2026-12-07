"""Watchlist loading and fuzzy name matching. Plain deterministic code, no LLM."""
import csv
import logging

from difflib import SequenceMatcher
from functools import lru_cache

from app.infrastructure.config import config

logger = logging.getLogger(__name__)

try:  # optional: faster matching if installed
    from rapidfuzz import fuzz
    MATCHER = "rapidfuzz"
except ImportError:  # standard library fallback, no install needed
    fuzz = None
    MATCHER = "difflib"


@lru_cache(maxsize=1)
def _index():
    """One searchable row per name or alias, pointing back to its entry."""
    with open(config.WATCHLIST_PATH, newline="", encoding="utf-8") as f:
        entries = list(csv.DictReader(f))
    rows = []
    for entry in entries:
        names = [entry["name"]] + [a.strip() for a in entry["aliases"].split("|") if a.strip()]
        rows.extend((n, entry) for n in names)
    return rows


def name_score(a: str, b: str) -> float:
    """Similarity 0-100, ignoring case and word order."""
    a = " ".join(sorted(a.lower().split()))
    b = " ".join(sorted(b.lower().split()))
    if fuzz is not None:
        return float(fuzz.ratio(a, b))
    return SequenceMatcher(None, a, b).ratio() * 100


def search_watchlist(name: str, country: str = "", top_n: int = config.TOP_N_CANDIDATES):
    """Return the top candidate watchlist entries for a name."""

    logger.debug("search_watchlist name=%s country=%s", name, country)
    scored = sorted(((name_score(name, n), n, e) for n, e in _index()),
                    key=lambda x: x[0], reverse=True)
    seen, results = set(), []
    for score, matched_name, entry in scored:
        if entry["id"] in seen:
            continue
        seen.add(entry["id"])
        results.append({
            "entry_id": entry["id"],
            "listed_name": entry["name"],
            "matched_on": matched_name,
            "name_score": round(score, 1),
            "listed_country": entry["country"],
            "country_matches": bool(country) and country.lower() == entry["country"].lower(),
            "type": entry["type"],
        })
        if len(results) == top_n:
            break
    logger.debug("Watchlist search completed: %d results", len(results))

    return results
