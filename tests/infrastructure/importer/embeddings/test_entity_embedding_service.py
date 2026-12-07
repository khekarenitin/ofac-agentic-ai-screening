
import hashlib
from unittest.mock import MagicMock, call, patch

import pytest

from app.infrastructure.config import config
from app.infrastructure.importer.embeddings.entity_embedding_service import (
    EntityEmbeddingService,
)


@pytest.fixture
def db_pool():
    return MagicMock()


@pytest.fixture
def service(db_pool):
    return EntityEmbeddingService(db_pool)


def make_document(entity_id, document_text):
    """
    Reproduce the row structure returned by ENTITY_DOCUMENT_SQL.

    Index 1 = entity_id
    Index 6 = document_text
    """
    return (
        16,
        entity_id,
        "Entity",
        "Example Name",
        None,
        None,
        document_text,
    )


def configure_cursor(db_pool, fetchall_result=None):
    conn = MagicMock()
    cursor = MagicMock()
    cursor.fetchall.return_value = fetchall_result or []

    db_pool.connection.return_value.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    return conn, cursor


# ---------------------------------------------------------------------
# fetch_entity_documents
# ---------------------------------------------------------------------

def test_fetch_entity_documents_executes_query(service, db_pool):
    documents = [
        make_document(101, "Entity type: Individual"),
        make_document(102, "Entity type: Organization"),
    ]
    _, cursor = configure_cursor(db_pool, documents)

    result = service.fetch_entity_documents(16)

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (16,)
    assert result == documents


# ---------------------------------------------------------------------
# generate_embeddings
# ---------------------------------------------------------------------

def test_generate_embeddings_uses_ollama(service):
    texts = ["Entity A", "Entity B"]
    vectors = [[0.1, 0.2], [0.3, 0.4]]

    with patch(
        "app.infrastructure.importer.embeddings.entity_embedding_service.OllamaEmbeddings"
    ) as embeddings_class:
        embeddings_class.return_value.embed_documents.return_value = vectors

        result = service.generate_embeddings(texts)

    embeddings_class.assert_called_once_with(
        model="nomic-embed-text:latest"
    )
    embeddings_class.return_value.embed_documents.assert_called_once_with(
        texts
    )
    assert result == vectors


def test_generate_embeddings_propagates_ollama_error(service):
    with patch(
        "app.infrastructure.importer.embeddings.entity_embedding_service.OllamaEmbeddings"
    ) as embeddings_class:
        embeddings_class.return_value.embed_documents.side_effect = RuntimeError(
            "Ollama unavailable"
        )

        with pytest.raises(RuntimeError, match="Ollama unavailable"):
            service.generate_embeddings(["Entity A"])


# ---------------------------------------------------------------------
# save_embeddings
# ---------------------------------------------------------------------

def test_save_embeddings_builds_records_and_executes_upsert(
    service, db_pool
):
    _, cursor = configure_cursor(db_pool)

    documents = [
        make_document(101, "Entity type: Individual"),
        make_document(102, "Entity type: Organization"),
    ]
    vectors = [
        [0.1, 0.2],
        [0.3, 0.4],
    ]

    service.save_embeddings(16, documents, vectors)

    cursor.executemany.assert_called_once()

    sql, records = cursor.executemany.call_args.args

    assert "INSERT INTO ofac.ofac_entity_embedding" in sql
    assert "ON CONFLICT (dataset_id, entity_id)" in sql
    assert len(records) == 2

    expected_hash_1 = hashlib.sha256(
        documents[0][6].encode("utf-8")
    ).hexdigest()

    expected_hash_2 = hashlib.sha256(
        documents[1][6].encode("utf-8")
    ).hexdigest()

    assert records[0] == (
        16,
        101,
        documents[0][6],
        vectors[0],
        config.EMBEDDING_MODEL,
        expected_hash_1,
    )

    assert records[1] == (
        16,
        102,
        documents[1][6],
        vectors[1],
        config.EMBEDDING_MODEL,
        expected_hash_2,
    )


def test_save_embeddings_with_empty_documents(service, db_pool):
    _, cursor = configure_cursor(db_pool)

    service.save_embeddings(16, [], [])

    cursor.executemany.assert_called_once()
    assert cursor.executemany.call_args.args[1] == []


def test_save_embeddings_propagates_database_error(service, db_pool):
    _, cursor = configure_cursor(db_pool)
    cursor.executemany.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        service.save_embeddings(
            16,
            [make_document(101, "Entity A")],
            [[0.1, 0.2]],
        )


# ---------------------------------------------------------------------
# get_pending_documents
# ---------------------------------------------------------------------

def test_get_pending_documents_skips_unchanged_documents(service, db_pool):
    documents = [
        make_document(101, "Entity A"),
        make_document(102, "Entity B"),
    ]

    existing = [
        (
            101,
            hashlib.sha256(b"Entity A").hexdigest(),
            config.EMBEDDING_MODEL,
        ),
        (
            102,
            hashlib.sha256(b"Entity B").hexdigest(),
            config.EMBEDDING_MODEL,
        ),
    ]

    _, cursor = configure_cursor(db_pool, existing)

    result = service.get_pending_documents(16, documents)

    assert result == []
    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (16,)


def test_get_pending_documents_includes_new_document(service, db_pool):
    documents = [make_document(101, "New Entity")]

    configure_cursor(db_pool, [])

    result = service.get_pending_documents(16, documents)

    assert result == documents


def test_get_pending_documents_includes_changed_document(service, db_pool):
    documents = [make_document(101, "Updated Entity")]

    existing = [
        (
            101,
            hashlib.sha256(b"Old Entity").hexdigest(),
            config.EMBEDDING_MODEL,
        )
    ]

    configure_cursor(db_pool, existing)

    result = service.get_pending_documents(16, documents)

    assert result == documents


def test_get_pending_documents_includes_model_changed_document(
    service, db_pool
):
    documents = [make_document(101, "Entity A")]

    existing = [
        (
            101,
            hashlib.sha256(b"Entity A").hexdigest(),
            "old-embedding-model",
        )
    ]

    configure_cursor(db_pool, existing)

    result = service.get_pending_documents(16, documents)

    assert result == documents


def test_get_pending_documents_handles_empty_documents(service, db_pool):
    configure_cursor(db_pool, [])

    result = service.get_pending_documents(16, [])

    assert result == []


# ---------------------------------------------------------------------
# process_dataset
# ---------------------------------------------------------------------

def test_process_dataset_processes_multiple_batches(service):
    documents = [
        make_document(101, "Entity A"),
        make_document(102, "Entity B"),
        make_document(103, "Entity C"),
        make_document(104, "Entity D"),
        make_document(105, "Entity E"),
    ]

    service.fetch_entity_documents = MagicMock(return_value=documents)
    service.get_pending_documents = MagicMock(return_value=documents)
    service.generate_embeddings = MagicMock(
        side_effect=[
            [[0.1], [0.2]],
            [[0.3], [0.4]],
            [[0.5]],
        ]
    )
    service.save_embeddings = MagicMock()

    service.process_dataset(16, batch_size=2)

    assert service.fetch_entity_documents.call_args.args == (16,)
    service.get_pending_documents.assert_called_once_with(16, documents)

    assert service.generate_embeddings.call_count == 3
    assert service.save_embeddings.call_count == 3

    assert service.save_embeddings.call_args_list == [
        call(16, documents[0:2], [[0.1], [0.2]]),
        call(16, documents[2:4], [[0.3], [0.4]]),
        call(16, documents[4:5], [[0.5]]),
    ]


def test_process_dataset_does_not_generate_when_no_documents_are_pending(
    service,
):
    documents = [
        make_document(101, "Entity A"),
    ]

    service.fetch_entity_documents = MagicMock(return_value=documents)
    service.get_pending_documents = MagicMock(return_value=[])
    service.generate_embeddings = MagicMock()
    service.save_embeddings = MagicMock()

    service.process_dataset(16, batch_size=100)

    service.generate_embeddings.assert_not_called()
    service.save_embeddings.assert_not_called()


def test_process_dataset_handles_empty_dataset(service):
    service.fetch_entity_documents = MagicMock(return_value=[])
    service.get_pending_documents = MagicMock(return_value=[])
    service.generate_embeddings = MagicMock()
    service.save_embeddings = MagicMock()

    service.process_dataset(16)

    service.get_pending_documents.assert_called_once_with(16, [])
    service.generate_embeddings.assert_not_called()
    service.save_embeddings.assert_not_called()


def test_process_dataset_propagates_embedding_error(service):
    documents = [make_document(101, "Entity A")]

    service.fetch_entity_documents = MagicMock(return_value=documents)
    service.get_pending_documents = MagicMock(return_value=documents)
    service.generate_embeddings = MagicMock(
        side_effect=RuntimeError("Embedding failed")
    )
    service.save_embeddings = MagicMock()

    with pytest.raises(RuntimeError, match="Embedding failed"):
        service.process_dataset(16)

    service.save_embeddings.assert_not_called()


# ---------------------------------------------------------------------
# main
# ---------------------------------------------------------------------

def test_main_opens_and_closes_database_pool(monkeypatch):
    import app.infrastructure.importer.embeddings.entity_embedding_service as module

    db_manager = MagicMock()
    service_instance = MagicMock()

    monkeypatch.setattr(
        "app.infrastructure.database.connection.db_manager",
        db_manager,
    )
    monkeypatch.setattr(
        module,
        "EntityEmbeddingService",
        MagicMock(return_value=service_instance),
    )

    module.main()

    db_manager.open_pool.assert_called_once()
    db_manager.close_pool.assert_called_once()
    service_instance.process_dataset.assert_called_once_with(
        dataset_id=16,
        batch_size=100,
    )


def test_main_closes_database_pool_when_processing_fails(monkeypatch):
    import app.infrastructure.importer.embeddings.entity_embedding_service as module

    db_manager = MagicMock()
    service_instance = MagicMock()
    service_instance.process_dataset.side_effect = RuntimeError(
        "Processing failed"
    )

    monkeypatch.setattr(
        "app.infrastructure.database.connection.db_manager",
        db_manager,
    )
    monkeypatch.setattr(
        module,
        "EntityEmbeddingService",
        MagicMock(return_value=service_instance),
    )

    with pytest.raises(RuntimeError, match="Processing failed"):
        module.main()

    db_manager.open_pool.assert_called_once()
    db_manager.close_pool.assert_called_once()
