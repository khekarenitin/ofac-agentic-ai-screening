
import pytest

from app.domain.screening.attribute_comparator import (
    assess_candidate,
    assess_candidates,
    apply_attribute_recommendation,
)


def test_country_alias_normalization():
    result = assess_candidate(
        {"type": "Individual", "nationality": "Indian"},
        {
            "entity_type": "Individual",
            "attributes": {"nationality": "India"},
            "name_score": 80,
        },
    )

    assert result["fields"]["nationality"]["status"] == "MATCH"


def test_place_of_birth_broad_match():
    result = assess_candidate(
        {"type": "Individual", "place_of_birth": "India"},
        {
            "entity_type": "Individual",
            "attributes": {"place_of_birth": "Mumbai, India"},
            "name_score": 80,
        },
    )

    assert result["fields"]["place_of_birth"]["status"] == "MATCH"


def test_matching_date_of_birth():
    result = assess_candidate(
        {
            "type": "Individual",
            "date_of_birth": "1980-01-01",
        },
        {
            "entity_type": "Individual",
            "attributes": {
                "date_of_birth": "1980-01-01"
            },
            "name_score": 80,
        },
    )

    assert result["fields"]["date_of_birth"]["status"] == "MATCH"


def test_mismatching_exact_date_of_birth():
    result = assess_candidate(
        {
            "type": "Individual",
            "date_of_birth": "1980-01-01",
        },
        {
            "entity_type": "Individual",
            "attributes": {
                "date_of_birth": "1981-01-01"
            },
            "name_score": 80,
        },
    )

    assert result["fields"]["date_of_birth"]["status"] == "MISMATCH"


def test_approximate_date_does_not_create_definite_mismatch():
    result = assess_candidate(
        {
            "type": "Individual",
            "date_of_birth": "1980-01-02",
        },
        {
            "entity_type": "Individual",
            "attributes": {
                "date_of_birth": {
                    "value": "1980-01-01",
                    "is_approximate": True,
                }
            },
            "name_score": 80,
        },
    )

    assert result["fields"]["date_of_birth"]["status"] == "UNKNOWN"


def test_missing_attributes_are_unknown():
    result = assess_candidate(
        {"type": "Individual"},
        {
            "entity_type": "Individual",
            "attributes": {},
            "name_score": 80,
        },
    )

    assert result["fields"]["date_of_birth"]["status"] == "UNKNOWN"
    assert result["fields"]["nationality"]["status"] == "UNKNOWN"
    assert result["fields"]["citizenship"]["status"] == "UNKNOWN"


def test_strong_name_and_two_matching_attributes_is_likely_match():
    result = assess_candidate(
        {
            "type": "Individual",
            "date_of_birth": "1980-01-01",
        },
        {
            "entity_type": "Individual",
            "attributes": {
                "date_of_birth": "1980-01-01",
            },
            "name_score": 95,
        },
    )

    assert result["match_count"] == 2
    assert result["mismatch_count"] == 0
    assert result["recommendation"] == "LIKELY_MATCH"


def test_strong_name_with_attribute_mismatch_is_potential_match():
    result = assess_candidate(
        {
            "type": "Individual",
            "date_of_birth": "1980-01-01",
        },
        {
            "entity_type": "Individual",
            "attributes": {
                "date_of_birth": "1981-01-01",
            },
            "name_score": 95,
        },
    )

    assert result["recommendation"] == "POTENTIAL_MATCH"


def test_moderate_name_without_mismatch_is_potential_match():
    result = assess_candidate(
        {"type": "Individual"},
        {
            "entity_type": "Individual",
            "attributes": {},
            "name_score": 80,
        },
    )

    assert result["recommendation"] == "POTENTIAL_MATCH"


def test_weak_name_evidence_is_clear():
    result = assess_candidate(
        {"type": "Individual"},
        {
            "entity_type": "Individual",
            "attributes": {},
            "name_score": 60,
        },
    )

    assert result["recommendation"] == "CLEAR"


def test_embedding_score_can_be_stronger_than_fuzzy_score():
    result = assess_candidate(
        {"type": "Individual"},
        {
            "entity_type": "Individual",
            "attributes": {},
            "name_score": 50,
            "name_similarity": 0.96,
        },
    )

    assert result["best_name_score"] == 0.96
    assert result["recommendation"] == "POTENTIAL_MATCH"


def test_assess_candidates_enriches_search_results():
    search_output = {
        "candidates": [
            {
                "entry_id": 100,
                "entity_type": "Individual",
                "attributes": {},
                "name_score": 80,
            },
            "invalid_candidate",
        ]
    }

    result = assess_candidates(
        {"name": "Test Person", "type": "Individual"},
        search_output,
    )

    assert len(result["candidates"]) == 1
    assert "attribute_assessment" in result["candidates"][0]


def test_assess_candidates_preserves_original_output():
    search_output = {"candidates": [{"entry_id": 100}]}

    result = assess_candidates(
        {"name": "Test", "type": "Individual"},
        search_output,
    )

    assert result is not search_output
    assert "attribute_assessment" not in search_output["candidates"][0]


def test_apply_attribute_recommendation_uses_strongest_result():
    result = {"decision": "CLEAR", "reason": "Model recommendation"}

    calls = [
        {
            "tool": "search_watchlist",
            "output": {
                "candidates": [
                    {
                        "attribute_assessment": {
                            "recommendation": "POTENTIAL_MATCH"
                        }
                    },
                    {
                        "attribute_assessment": {
                            "recommendation": "LIKELY_MATCH"
                        }
                    },
                ]
            },
        }
    ]

    updated = apply_attribute_recommendation(result, calls)

    assert updated["decision"] == "LIKELY_MATCH"
    assert "Deterministic attribute assessment" in updated["reason"]


def test_no_watchlist_recommendation_defaults_to_clear():
    result = {"decision": "POTENTIAL_MATCH", "reason": "Model reason"}

    updated = apply_attribute_recommendation(result, [])

    assert updated["decision"] == "CLEAR"
