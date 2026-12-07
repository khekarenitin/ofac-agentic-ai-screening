
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from psycopg import OperationalError

from app.infrastructure.watchlist.postgres_watchlist_provider import (
    PostgresWatchlistProvider,
    NoLoadedDatasetError,
    DatabaseUnavailableError,
)


@pytest.fixture
def provider():
    return PostgresWatchlistProvider()


@pytest.fixture
def mock_database():
    connection = MagicMock()
    cursor = MagicMock()

    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection
    connection_context.__exit__.return_value = False

    cursor_context = MagicMock()
    cursor_context.__enter__.return_value = cursor
    cursor_context.__exit__.return_value = False

    connection.cursor.return_value = cursor_context

    return connection_context, cursor


def test_empty_attributes_structure(provider):
    assert provider._empty_attributes() == {
        "date_of_birth": [],
        "place_of_birth": [],
        "nationality": [],
        "citizenship": [],
    }


def test_fetch_candidate_attributes_returns_empty_for_no_candidates(provider):
    cursor = MagicMock()

    result = provider._fetch_candidate_attributes(
        cursor, 16, []
    )

    assert result == {}
    cursor.execute.assert_not_called()


def test_fetch_candidate_attributes_groups_features_by_entity(provider):
    cursor = MagicMock()
    cursor.fetchall.return_value = [
        {
            "entity_id": 100,
            "feature_type": "Birthdate",
            "feature_value": "1990-05-20",
        },
        {
            "entity_id": 100,
            "feature_type": "Place of Birth",
            "feature_value": "Mumbai, India",
        },
        {
            "entity_id": 100,
            "feature_type": "Nationality Country",
            "feature_value": "India",
        },
        {
            "entity_id": 100,
            "feature_type": "Citizenship Country",
            "feature_value": "India",
        },
        {
            "entity_id": 200,
            "feature_type": "Birthdate",
            "feature_value": "1985-01-10",
        },
    ]

    result = provider._fetch_candidate_attributes(
        cursor,
        16,
        [{"entry_id": 100}, {"entry_id": 200}],
    )

    assert result[100]["date_of_birth"] == ["1990-05-20"]
    assert result[100]["place_of_birth"] == ["Mumbai, India"]
    assert result[100]["nationality"] == ["India"]
    assert result[100]["citizenship"] == ["India"]
    assert result[200]["date_of_birth"] == ["1985-01-10"]


def test_fetch_candidate_attributes_ignores_duplicate_values(provider):
    cursor = MagicMock()
    cursor.fetchall.return_value = [
        {
            "entity_id": 100,
            "feature_type": "Nationality Country",
            "feature_value": "India",
        },
        {
            "entity_id": 100,
            "feature_type": "Nationality Country",
            "feature_value": "India",
        },
    ]

    result = provider._fetch_candidate_attributes(
        cursor, 16, [{"entry_id": 100}]
    )

    assert result[100]["nationality"] == ["India"]


def test_search_raises_when_no_loaded_dataset(provider, mock_database):
    connection_context, cursor = mock_database
    cursor.fetchone.return_value = None

    with patch(
        "app.infrastructure.watchlist.postgres_watchlist_provider."
        "db_manager.get_connection",
        return_value=connection_context,
    ):
        with pytest.raises(NoLoadedDatasetError):
            provider.search("HIZBALLAH")

    assert cursor.execute.call_count == 1


def test_search_merges_fuzzy_and_embedding_results(
    provider, mock_database
):
    connection_context, cursor = mock_database

    cursor.fetchone.return_value = {
        "dataset_id": 16,
        "data_as_of": datetime(2026, 11, 29, tzinfo=timezone.utc),
    }

    fuzzy_candidates = [
        {
            "entry_id": 100,
            "listed_name": "HIZBALLAH",
            "matched_on": "HIZBALLAH",
            "name_score": 95.0,
            "entity_type": "Entity",
        }
    ]

    cursor.fetchall.side_effect = [
        fuzzy_candidates,  # Fuzzy search
        [  # Attribute search
            {
                "entity_id": 100,
                "feature_type": "Nationality Country",
                "feature_value": "Lebanon",
            }
        ],
    ]

    with (
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "db_manager.get_connection",
            return_value=connection_context,
        ),
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "EntityRetrievalService"
        ) as retrieval_class,
    ):
        retrieval = retrieval_class.return_value
        retrieval.search_similar_entities.return_value = [
            {"entity_id": 100, "similarity": 0.91}
        ]
        retrieval.search_similar_names.return_value = [
            {
                "entity_id": 100,
                "similarity": 0.93,
                "name_text": "HIZB ALLAH",
            }
        ]

        result = provider.search("HIZBALLAH", country="Lebanon")

    assert result["source"] == "postgres"
    assert result["dataset_id"] == 16
    assert len(result["candidates"]) == 1

    candidate = result["candidates"][0]

    assert candidate["entry_id"] == 100
    assert candidate["name_score"] == 95.0
    assert candidate["name_similarity"] == 0.93
    assert candidate["document_similarity"] == 0.91
    assert candidate["embedding_matched_name"] == "HIZB ALLAH"
    assert candidate["match_sources"] == [
        "fuzzy",
        "name_embedding",
        "document_embedding",
    ]
    assert candidate["attributes"]["nationality"] == ["Lebanon"]

    retrieval.search_similar_entities.assert_called_once()
    retrieval.search_similar_names.assert_called_once()


def test_search_enriches_semantic_only_candidate(
    provider, mock_database
):
    connection_context, cursor = mock_database

    cursor.fetchone.return_value = {
        "dataset_id": 16,
        "data_as_of": None,
    }

    cursor.fetchall.side_effect = [
        [],  # No fuzzy candidates
        [  # Candidate metadata
            {
                "entry_id": 200,
                "listed_name": "GLOBAL IMPORTS INC",
                "matched_on": "GLOBAL IMPORTS INC",
                "entity_type": "Entity",
            }
        ],
        [],  # No attributes
    ]

    with (
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "db_manager.get_connection",
            return_value=connection_context,
        ),
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "EntityRetrievalService"
        ) as retrieval_class,
    ):
        retrieval = retrieval_class.return_value
        retrieval.search_similar_entities.return_value = [
            {"entity_id": 200, "similarity": 0.90}
        ]
        retrieval.search_similar_names.return_value = [
            {
                "entity_id": 200,
                "similarity": 0.85,
                "name_text": "GLOBAL IMPORTS",
            }
        ]

        result = provider.search("GLOBAL IMPORTS")

    candidate = result["candidates"][0]

    assert candidate["entry_id"] == 200
    assert candidate["listed_name"] == "GLOBAL IMPORTS INC"
    assert candidate["entity_type"] == "Entity"
    assert candidate["document_similarity"] == 0.9
    assert candidate["attributes"] == provider._empty_attributes()
    assert result["data_as_of"] is None
    assert candidate["name_similarity"] == 0.85
    assert candidate["embedding_matched_name"] == "GLOBAL IMPORTS"
    assert candidate["document_similarity"] == 0.9

def test_search_excludes_candidates_below_ranking_threshold(
    provider, mock_database
):
    connection_context, cursor = mock_database

    cursor.fetchone.return_value = {
        "dataset_id": 16,
        "data_as_of": None,
    }
    cursor.fetchall.return_value = [
        {
            "entry_id": 300,
            "listed_name": "UNRELATED NAME",
            "matched_on": "UNRELATED NAME",
            "name_score": 50.0,
            "entity_type": "Entity",
        }
    ]

    with (
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "db_manager.get_connection",
            return_value=connection_context,
        ),
        patch(
            "app.infrastructure.watchlist.postgres_watchlist_provider."
            "EntityRetrievalService"
        ) as retrieval_class,
    ):
        retrieval = retrieval_class.return_value
        retrieval.search_similar_entities.return_value = []
        retrieval.search_similar_names.return_value = []

        result = provider.search("SOME QUERY")

    assert result["candidates"] == []


def test_search_translates_database_connection_error(provider):
    with patch(
        "app.infrastructure.watchlist.postgres_watchlist_provider."
        "db_manager.get_connection",
        side_effect=OperationalError("connection refused"),
    ):
        with pytest.raises(DatabaseUnavailableError):
            provider.search("HIZBALLAH")
