
from app.domain.screening.candidate_ranking_service import (
    CandidateRankingService,
)


def test_empty_candidates():
    service = CandidateRankingService()

    assert service.rank_candidates([]) == []


def test_candidates_below_threshold_are_excluded():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": 60,
            "name_similarity": 0.70,
        }
    ]

    assert service.rank_candidates(candidates) == []


def test_candidates_at_threshold_are_included():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": 75,
            "name_similarity": 0,
        }
    ]

    result = service.rank_candidates(candidates)

    assert len(result) == 1
    assert result[0]["relevance_score"] == 0.75


def test_strongest_name_evidence_determines_relevance():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": 80,
            "name_similarity": 0.95,
            "document_similarity": 0.99,
        }
    ]

    result = service.rank_candidates(candidates)

    assert result[0]["relevance_score"] == 0.95


def test_document_similarity_alone_does_not_qualify_candidate():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": 60,
            "name_similarity": 0.70,
            "document_similarity": 0.99,
        }
    ]

    assert service.rank_candidates(candidates) == []


def test_candidates_are_ranked_by_relevance():
    service = CandidateRankingService()

    candidates = [
        {"entry_id": 1, "name_score": 80},
        {"entry_id": 2, "name_score": 95},
        {"entry_id": 3, "name_score": 85},
    ]

    result = service.rank_candidates(candidates)

    assert [item["entry_id"] for item in result] == [2, 3, 1]


def test_document_similarity_breaks_relevance_ties():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": 90,
            "document_similarity": 0.80,
        },
        {
            "entry_id": 2,
            "name_score": 90,
            "document_similarity": 0.95,
        },
    ]

    result = service.rank_candidates(candidates)

    assert [item["entry_id"] for item in result] == [2, 1]


def test_limit_restricts_number_of_candidates():
    service = CandidateRankingService()

    candidates = [
        {"entry_id": 1, "name_score": 80},
        {"entry_id": 2, "name_score": 95},
        {"entry_id": 3, "name_score": 85},
    ]

    result = service.rank_candidates(candidates, limit=2)

    assert len(result) == 2
    assert [item["entry_id"] for item in result] == [2, 3]


def test_invalid_name_scores_default_to_zero():
    service = CandidateRankingService()

    candidates = [
        {
            "entry_id": 1,
            "name_score": "invalid",
            "name_similarity": None,
        }
    ]

    assert service.rank_candidates(candidates) == []
