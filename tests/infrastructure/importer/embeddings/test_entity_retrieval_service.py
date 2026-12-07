
from unittest.mock import MagicMock, patch

import pytest

from app.infrastructure.importer.embeddings.entity_retrieval_service import (
    EntityRetrievalService,
)


MODULE = "app.infrastructure.importer.embeddings.entity_retrieval_service"


@pytest.fixture
def db_pool():
    pool = MagicMock()
    conn = MagicMock()
    cursor = MagicMock()

    pool.connection.return_value.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    return pool


@pytest.fixture
def service(db_pool):
    with patch(f"{MODULE}.OllamaEmbeddings") as embeddings_class:
        embeddings = embeddings_class.return_value
        embeddings.embed_query.return_value = [0.1, 0.2, 0.3]

        instance = EntityRetrievalService(db_pool=db_pool)
        instance.embeddings = embeddings

        yield instance


def get_cursor(db_pool):
    conn = db_pool.connection.return_value.__enter__.return_value
    return conn.cursor.return_value.__enter__.return_value


# ---------------------------------------------------------
# Initialization
# ---------------------------------------------------------

def test_initialization_uses_supplied_db_pool(db_pool):
    with patch(f"{MODULE}.OllamaEmbeddings"):
        service = EntityRetrievalService(db_pool=db_pool)

    assert service.db_pool is db_pool


def test_initialization_uses_global_db_pool():
    global_pool = MagicMock()

    with (
        patch(f"{MODULE}.db_manager.pool", global_pool),
        patch(f"{MODULE}.OllamaEmbeddings"),
    ):
        service = EntityRetrievalService()

    assert service.db_pool is global_pool


def test_initialization_creates_ollama_embeddings(db_pool):
    with patch(f"{MODULE}.OllamaEmbeddings") as embeddings_class:
        EntityRetrievalService(db_pool=db_pool)

    embeddings_class.assert_called_once()


# ---------------------------------------------------------
# Query embedding
# ---------------------------------------------------------

def test_generate_query_embedding(service):
    result = service.generate_query_embedding("PARTY OF GOD")

    assert result == [0.1, 0.2, 0.3]
    service.embeddings.embed_query.assert_called_once_with("PARTY OF GOD")


def test_generate_query_embedding_propagates_error(service):
    service.embeddings.embed_query.side_effect = RuntimeError(
        "Embedding generation failed"
    )

    with pytest.raises(RuntimeError, match="Embedding generation failed"):
        service.generate_query_embedding("PARTY OF GOD")


# ---------------------------------------------------------
# Full-document retrieval
# ---------------------------------------------------------

def test_search_similar_entities_returns_mapped_results(service, db_pool):
    cursor = get_cursor(db_pool)
    cursor.fetchall.return_value = [
        (101, "HIZBALLAH document", 0.95),
        (102, "Another entity document", 0.82),
    ]

    results = service.search_similar_entities(
        query="PARTY OF GOD",
        dataset_id=16,
        limit=5,
    )

    assert results == [
        {
            "entity_id": 101,
            "document_text": "HIZBALLAH document",
            "similarity": 0.95,
        },
        {
            "entity_id": 102,
            "document_text": "Another entity document",
            "similarity": 0.82,
        },
    ]

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (
        [0.1, 0.2, 0.3],
        16,
        [0.1, 0.2, 0.3],
        5,
    )


def test_search_similar_entities_returns_empty_list(service, db_pool):
    cursor = get_cursor(db_pool)
    cursor.fetchall.return_value = []

    results = service.search_similar_entities(
        query="UNKNOWN ENTITY",
        dataset_id=16,
    )

    assert results == []


def test_search_similar_entities_propagates_database_error(service, db_pool):
    cursor = get_cursor(db_pool)
    cursor.fetchall.side_effect = RuntimeError("Database unavailable")

    with pytest.raises(RuntimeError, match="Database unavailable"):
        service.search_similar_entities(
            query="PARTY OF GOD",
            dataset_id=16,
        )


# ---------------------------------------------------------
# Full-document entity similarity
# ---------------------------------------------------------

def test_get_entity_similarity_returns_database_row(service, db_pool):
    cursor = get_cursor(db_pool)
    expected = (101, 0.91)
    cursor.fetchone.return_value = expected

    result = service.get_entity_similarity(
        query="PARTY OF GOD",
        dataset_id=16,
        entity_id=101,
    )

    assert result == expected
    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (
        [0.1, 0.2, 0.3],
        16,
        101,
    )


def test_get_entity_similarity_returns_none_when_not_found(
    service, db_pool
):
    cursor = get_cursor(db_pool)
    cursor.fetchone.return_value = None

    result = service.get_entity_similarity(
        query="UNKNOWN ENTITY",
        dataset_id=16,
        entity_id=999,
    )

    assert result is None


# ---------------------------------------------------------
# Name and alias retrieval
# ---------------------------------------------------------

def test_search_similar_names_returns_mapped_results(service, db_pool):
    cursor = get_cursor(db_pool)
    cursor.fetchall.return_value = [
        (101, 201, 301, "HIZBALLAH", True, False, 0.96),
        (102, 202, None, "PARTY OF GOD", False, True, 0.89),
    ]

    results = service.search_similar_names(
        query="PARTY OF GOD",
        dataset_id=16,
        limit=5,
    )

    assert results == [
        {
            "entity_id": 101,
            "name_id": 201,
            "translation_id": 301,
            "name_text": "HIZBALLAH",
            "is_primary": True,
            "is_low_quality": False,
            "similarity": 0.96,
        },
        {
            "entity_id": 102,
            "name_id": 202,
            "translation_id": None,
            "name_text": "PARTY OF GOD",
            "is_primary": False,
            "is_low_quality": True,
            "similarity": 0.89,
        },
    ]

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (
        [0.1, 0.2, 0.3],
        16,
        True,
        [0.1, 0.2, 0.3],
        5,
    )


def test_search_similar_names_excludes_low_quality_when_requested(
    service, db_pool
):
    cursor = get_cursor(db_pool)
    cursor.fetchall.return_value = []

    results = service.search_similar_names(
        query="PARTY OF GOD",
        dataset_id=16,
        limit=10,
        include_low_quality=False,
    )

    assert results == []
    assert cursor.execute.call_args.args[1] == (
        [0.1, 0.2, 0.3],
        16,
        False,
        [0.1, 0.2, 0.3],
        10,
    )


def test_search_similar_names_returns_empty_list(service, db_pool):
    cursor = get_cursor(db_pool)
    cursor.fetchall.return_value = []

    results = service.search_similar_names(
        query="UNKNOWN NAME",
        dataset_id=16,
    )

    assert results == []


# ---------------------------------------------------------
# Entity name similarity
# ---------------------------------------------------------

def test_get_entity_name_similarity_returns_mapped_result(
    service, db_pool
):
    cursor = get_cursor(db_pool)
    cursor.fetchone.return_value = (
        101,
        201,
        301,
        "HIZBALLAH",
        True,
        False,
        0.97,
    )

    result = service.get_entity_name_similarity(
        query="PARTY OF GOD",
        dataset_id=16,
        entity_id=101,
    )

    assert result == {
        "entity_id": 101,
        "name_id": 201,
        "translation_id": 301,
        "name_text": "HIZBALLAH",
        "is_primary": True,
        "is_low_quality": False,
        "similarity": 0.97,
    }

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (
        [0.1, 0.2, 0.3],
        16,
        101,
        [0.1, 0.2, 0.3],
    )


def test_get_entity_name_similarity_returns_none_when_not_found(
    service, db_pool
):
    cursor = get_cursor(db_pool)
    cursor.fetchone.return_value = None

    result = service.get_entity_name_similarity(
        query="UNKNOWN NAME",
        dataset_id=16,
        entity_id=999,
    )

    assert result is None
