
import hashlib
from unittest.mock import MagicMock, call, patch

import pytest

from app.infrastructure.config import config
from app.infrastructure.importer.embeddings.entity_name_embedding_service import (
    EntityNameEmbeddingService,
)


@pytest.fixture
def service():
    with patch(
        "app.infrastructure.importer.embeddings.entity_name_embedding_service.OllamaEmbeddings"
    ) as embeddings_class:
        instance = EntityNameEmbeddingService()
        yield instance, embeddings_class


@pytest.fixture
def db_manager():
    with patch(
        "app.infrastructure.importer.embeddings.entity_name_embedding_service.db_manager"
    ) as manager:
        yield manager


def make_name(
    translation_id,
    name_text,
    entity_id=101,
    name_id=201,
    dataset_id=16,
    is_primary=True,
    is_low_quality=False,
):
    return (
        dataset_id,
        entity_id,
        name_id,
        translation_id,
        name_text,
        is_primary,
        is_low_quality,
    )


def configure_connection(manager, fetchall_result=None):
    conn = MagicMock()
    cursor = MagicMock()
    cursor.fetchall.return_value = fetchall_result or []

    manager.get_connection.return_value.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    return conn, cursor


# ---------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------

def test_initializes_ollama_embeddings(service):
    instance, embeddings_class = service

    embeddings_class.assert_called_once_with(
        model=config.EMBEDDING_MODEL
    )
    assert instance.embeddings is embeddings_class.return_value


# ---------------------------------------------------------------------
# calculate_hash
# ---------------------------------------------------------------------

def test_calculate_hash():
    text = "Hizballah"

    result = EntityNameEmbeddingService.calculate_hash(text)

    expected = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert result == expected


def test_calculate_hash_empty_string():
    result = EntityNameEmbeddingService.calculate_hash("")

    assert result == hashlib.sha256(b"").hexdigest()


# ---------------------------------------------------------------------
# fetch_entity_names
# ---------------------------------------------------------------------

def test_fetch_entity_names_executes_query(db_manager, service):
    instance, _ = service
    names = [make_name(301, "Hizballah")]
    _, cursor = configure_connection(db_manager, names)

    result = instance.fetch_entity_names(16)

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (16,)
    assert result == names


def test_fetch_entity_names_propagates_database_error(
    db_manager, service
):
    instance, _ = service
    conn = MagicMock()
    cursor = MagicMock()
    cursor.execute.side_effect = RuntimeError("Database error")

    db_manager.get_connection.return_value.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value = cursor

    with pytest.raises(RuntimeError, match="Database error"):
        instance.fetch_entity_names(16)


# ---------------------------------------------------------------------
# get_pending_names
# ---------------------------------------------------------------------

def test_get_pending_names_skips_unchanged_names(
    db_manager, service
):
    instance, _ = service
    names = [
        make_name(301, "Hizballah"),
        make_name(302, "Hizb Allah"),
    ]

    existing = [
        (
            301,
            instance.calculate_hash("Hizballah"),
            config.EMBEDDING_MODEL,
        ),
        (
            302,
            instance.calculate_hash("Hizb Allah"),
            config.EMBEDDING_MODEL,
        ),
    ]

    _, cursor = configure_connection(db_manager, existing)

    result = instance.get_pending_names(16, names)

    cursor.execute.assert_called_once()
    assert cursor.execute.call_args.args[1] == (16,)
    assert result == []


def test_get_pending_names_includes_new_names(db_manager, service):
    instance, _ = service
    names = [make_name(301, "Hizballah")]

    configure_connection(db_manager, [])

    result = instance.get_pending_names(16, names)

    assert len(result) == 1
    assert result[0][0] == names[0]
    assert result[0][1] == instance.calculate_hash("Hizballah")


def test_get_pending_names_includes_changed_names(
    db_manager, service
):
    instance, _ = service
    names = [make_name(301, "Updated Name")]

    existing = [
        (
            301,
            instance.calculate_hash("Old Name"),
            config.EMBEDDING_MODEL,
        )
    ]

    configure_connection(db_manager, existing)

    result = instance.get_pending_names(16, names)

    assert len(result) == 1
    assert result[0][0] == names[0]


def test_get_pending_names_includes_model_changed_names(
    db_manager, service
):
    instance, _ = service
    names = [make_name(301, "Hizballah")]

    existing = [
        (
            301,
            instance.calculate_hash("Hizballah"),
            "old-embedding-model",
        )
    ]

    configure_connection(db_manager, existing)

    result = instance.get_pending_names(16, names)

    assert len(result) == 1


def test_get_pending_names_handles_empty_names(
    db_manager, service
):
    instance, _ = service
    configure_connection(db_manager, [])

    result = instance.get_pending_names(16, [])

    assert result == []


# ---------------------------------------------------------------------
# save_embeddings
# ---------------------------------------------------------------------

def test_save_embeddings_maps_records_and_executes_upsert(
    db_manager, service
):
    instance, _ = service
    _, cursor = configure_connection(db_manager)

    row = make_name(
        translation_id=301,
        name_text="Hizballah",
        entity_id=101,
        name_id=201,
        is_primary=True,
        is_low_quality=False,
    )
    document_hash = instance.calculate_hash("Hizballah")
    batch = [(row, document_hash)]
    vectors = [[0.1, 0.2, 0.3]]

    instance.save_embeddings(batch, vectors)

    cursor.executemany.assert_called_once()
    sql, records = cursor.executemany.call_args.args

    assert "INSERT INTO ofac.ofac_entity_name_embedding" in sql
    assert "ON CONFLICT (dataset_id, translation_id)" in sql

    assert records == [
        (
            16,
            101,
            201,
            301,
            "Hizballah",
            True,
            False,
            [0.1, 0.2, 0.3],
            config.EMBEDDING_MODEL,
            document_hash,
        )
    ]


def test_save_embeddings_handles_empty_batch(db_manager, service):
    instance, _ = service
    _, cursor = configure_connection(db_manager)

    instance.save_embeddings([], [])

    cursor.executemany.assert_called_once()
    assert cursor.executemany.call_args.args[1] == []


def test_save_embeddings_propagates_database_error(
    db_manager, service
):
    instance, _ = service
    _, cursor = configure_connection(db_manager)
    cursor.executemany.side_effect = RuntimeError("Database error")

    row = make_name(301, "Hizballah")
    batch = [(row, instance.calculate_hash("Hizballah"))]

    with pytest.raises(RuntimeError, match="Database error"):
        instance.save_embeddings(batch, [[0.1, 0.2]])


# ---------------------------------------------------------------------
# process_dataset
# ---------------------------------------------------------------------

def test_process_dataset_processes_multiple_batches(service):
    instance, _ = service

    names = [
        make_name(301, "Name A"),
        make_name(302, "Name B"),
        make_name(303, "Name C"),
        make_name(304, "Name D"),
        make_name(305, "Name E"),
    ]

    pending = [
        (row, instance.calculate_hash(row[4]))
        for row in names
    ]

    instance.fetch_entity_names = MagicMock(return_value=names)
    instance.get_pending_names = MagicMock(return_value=pending)
    instance.embeddings.embed_documents = MagicMock(
        side_effect=[
            [[0.1], [0.2]],
            [[0.3], [0.4]],
            [[0.5]],
        ]
    )
    instance.save_embeddings = MagicMock()

    instance.process_dataset(16, batch_size=2)

    instance.fetch_entity_names.assert_called_once_with(16)
    instance.get_pending_names.assert_called_once_with(16, names)

    assert instance.embeddings.embed_documents.call_args_list == [
        call(["Name A", "Name B"]),
        call(["Name C", "Name D"]),
        call(["Name E"]),
    ]

    assert instance.save_embeddings.call_count == 3
    assert instance.save_embeddings.call_args_list == [
        call(pending[0:2], [[0.1], [0.2]]),
        call(pending[2:4], [[0.3], [0.4]]),
        call(pending[4:5], [[0.5]]),
    ]


def test_process_dataset_handles_no_pending_names(service):
    instance, _ = service

    names = [make_name(301, "Hizballah")]

    instance.fetch_entity_names = MagicMock(return_value=names)
    instance.get_pending_names = MagicMock(return_value=[])
    instance.embeddings.embed_documents = MagicMock()
    instance.save_embeddings = MagicMock()

    instance.process_dataset(16)

    instance.embeddings.embed_documents.assert_not_called()
    instance.save_embeddings.assert_not_called()


def test_process_dataset_handles_empty_dataset(service):
    instance, _ = service

    instance.fetch_entity_names = MagicMock(return_value=[])
    instance.get_pending_names = MagicMock(return_value=[])
    instance.embeddings.embed_documents = MagicMock()
    instance.save_embeddings = MagicMock()

    instance.process_dataset(16)

    instance.get_pending_names.assert_called_once_with(16, [])
    instance.embeddings.embed_documents.assert_not_called()
    instance.save_embeddings.assert_not_called()


def test_process_dataset_propagates_embedding_error(service):
    instance, _ = service

    names = [make_name(301, "Hizballah")]
    pending = [
        (names[0], instance.calculate_hash("Hizballah"))
    ]

    instance.fetch_entity_names = MagicMock(return_value=names)
    instance.get_pending_names = MagicMock(return_value=pending)
    instance.embeddings.embed_documents.side_effect = RuntimeError(
        "Embedding failed"
    )
    instance.save_embeddings = MagicMock()

    with pytest.raises(RuntimeError, match="Embedding failed"):
        instance.process_dataset(16)

    instance.save_embeddings.assert_not_called()
