
from unittest.mock import MagicMock

import pytest

from app.infrastructure.importer import import_service
from app.infrastructure.importer.import_service import SdnImportService


@pytest.fixture
def repositories():
    return {
        "dataset": MagicMock(),
        "reference": MagicMock(),
        "feature_type": MagicMock(),
        "entity": MagicMock(),
    }


@pytest.fixture
def service(repositories):
    repositories["dataset"].create.return_value = 101

    return SdnImportService(
        dataset_repository=repositories["dataset"],
        reference_value_repository=repositories["reference"],
        feature_type_repository=repositories["feature_type"],
        entity_repository=repositories["entity"],
        batch_size=2,
    )


@pytest.fixture
def mock_embedding_services(monkeypatch):
    full_embedding = MagicMock()
    name_embedding = MagicMock()

    monkeypatch.setattr(
        import_service,
        "EntityEmbeddingService",
        MagicMock(return_value=full_embedding),
    )
    monkeypatch.setattr(
        import_service,
        "EntityNameEmbeddingService",
        MagicMock(return_value=name_embedding),
    )

    return full_embedding, name_embedding


def create_xml_file(tmp_path):
    file_path = tmp_path / "ofac.xml"
    file_path.write_text("<root/>", encoding="utf-8")
    return file_path


def capture_batches(mock_repository, method_name):
    """Capture batch snapshots because production code clears batches after insertion."""
    captured_batches = []

    getattr(mock_repository, method_name).side_effect = (
        lambda batch: captured_batches.append(
            [dict(record) for record in batch]
        )
    )

    return captured_batches


# ------------------------------------------------------------------
# Initialization and validation
# ------------------------------------------------------------------

def test_default_batch_size(repositories):
    service = SdnImportService(
        repositories["dataset"],
        repositories["reference"],
        repositories["feature_type"],
        repositories["entity"],
    )

    assert service.batch_size == 500


def test_custom_batch_size(repositories):
    service = SdnImportService(
        repositories["dataset"],
        repositories["reference"],
        repositories["feature_type"],
        repositories["entity"],
        batch_size=100,
    )

    assert service.batch_size == 100


@pytest.mark.parametrize("batch_size", [0, -1, -100])
def test_invalid_batch_size(repositories, batch_size):
    with pytest.raises(
        ValueError,
        match="batch_size must be greater than zero",
    ):
        SdnImportService(
            repositories["dataset"],
            repositories["reference"],
            repositories["feature_type"],
            repositories["entity"],
            batch_size=batch_size,
        )


# ------------------------------------------------------------------
# Reference values and feature types
# ------------------------------------------------------------------

def test_import_reference_values(service, repositories):
    captured = capture_batches(repositories["reference"], "create_batch")

    records = [
        {"ref_id": "1", "reference_value": "India"},
        {"ref_id": "2", "reference_value": "USA"},
    ]

    count = service._import_reference_values(records, 101)

    assert count == 2
    assert captured == [[
        {"ref_id": "1", "reference_value": "India", "dataset_id": 101},
        {"ref_id": "2", "reference_value": "USA", "dataset_id": 101},
    ]]


def test_import_feature_types(service, repositories):
    captured = capture_batches(
        repositories["feature_type"], "create_batch"
    )

    records = [
        {"feature_type_id": "1", "feature_type": "DOB"},
        {"feature_type_id": "2", "feature_type": "POB"},
    ]

    count = service._import_feature_types(records, 101)

    assert count == 2
    assert captured == [[
        {"feature_type_id": "1", "feature_type": "DOB", "dataset_id": 101},
        {"feature_type_id": "2", "feature_type": "POB", "dataset_id": 101},
    ]]


def test_import_empty_reference_values(service, repositories):
    count = service._import_reference_values([], 101)

    assert count == 0
    repositories["reference"].create_batch.assert_not_called()


def test_import_empty_feature_types(service, repositories):
    count = service._import_feature_types([], 101)

    assert count == 0
    repositories["feature_type"].create_batch.assert_not_called()


def test_insert_batches_multiple_full_batches(service, repositories):
    captured = capture_batches(repositories["reference"], "create_batch")

    records = [
        {"id": 1},
        {"id": 2},
        {"id": 3},
        {"id": 4},
    ]

    count = service._insert_batches(
        records,
        repositories["reference"],
        101,
        "reference values",
    )

    assert count == 4
    assert [len(batch) for batch in captured] == [2, 2]


def test_insert_batches_final_partial_batch(service, repositories):
    captured = capture_batches(repositories["reference"], "create_batch")

    records = [{"id": 1}, {"id": 2}, {"id": 3}]

    count = service._insert_batches(
        records,
        repositories["reference"],
        101,
        "reference values",
    )

    assert count == 3
    assert [len(batch) for batch in captured] == [2, 1]
    assert captured[-1] == [{"id": 3, "dataset_id": 101}]


def test_insert_batches_accepts_generator(service, repositories):
    captured = capture_batches(repositories["reference"], "create_batch")

    records = ({"id": i} for i in range(3))

    count = service._insert_batches(
        records,
        repositories["reference"],
        101,
        "reference values",
    )

    assert count == 3
    assert [len(batch) for batch in captured] == [2, 1]


# ------------------------------------------------------------------
# Entity import and batching
# ------------------------------------------------------------------

def test_import_entities(service, repositories):
    captured = capture_batches(repositories["entity"], "insert_batch")

    service.mapper.map_entity = MagicMock(
        side_effect=[
            {"entity_id": "E1"},
            {"entity_id": "E2"},
        ]
    )

    parser = MagicMock()
    parser.parse.return_value = [
        {"id": "E1"},
        {"id": "E2"},
    ]

    count = service._import_entities(parser, 101)

    assert count == 2
    assert captured == [[
        {"entity_id": "E1", "dataset_id": 101},
        {"entity_id": "E2", "dataset_id": 101},
    ]]


def test_import_entities_assigns_dataset_id(service, repositories):
    captured = capture_batches(repositories["entity"], "insert_batch")

    service.mapper.map_entity = MagicMock(
        return_value={"entity_id": "E1"}
    )

    parser = MagicMock()
    parser.parse.return_value = [{"id": "E1"}]

    service._import_entities(parser, 55)

    assert captured[0][0]["dataset_id"] == 55


def test_import_entities_exact_batch_size(service, repositories):
    captured = capture_batches(repositories["entity"], "insert_batch")

    service.mapper.map_entity = MagicMock(
        side_effect=[
            {"entity_id": "E1"},
            {"entity_id": "E2"},
        ]
    )

    parser = MagicMock()
    parser.parse.return_value = [{"id": "E1"}, {"id": "E2"}]

    count = service._import_entities(parser, 101)

    assert count == 2
    assert len(captured) == 1
    assert len(captured[0]) == 2


def test_import_entities_multiple_batches(service, repositories):
    captured = capture_batches(repositories["entity"], "insert_batch")

    service.mapper.map_entity = MagicMock(
        side_effect=[
            {"entity_id": f"E{i}"} for i in range(5)
        ]
    )

    parser = MagicMock()
    parser.parse.return_value = [
        {"id": f"E{i}"} for i in range(5)
    ]

    count = service._import_entities(parser, 101)

    assert count == 5
    assert [len(batch) for batch in captured] == [2, 2, 1]


def test_import_entities_final_partial_batch(service, repositories):
    captured = capture_batches(repositories["entity"], "insert_batch")

    service.mapper.map_entity = MagicMock(
        side_effect=[
            {"entity_id": "E1"},
            {"entity_id": "E2"},
            {"entity_id": "E3"},
        ]
    )

    parser = MagicMock()
    parser.parse.return_value = [
        {"id": "E1"},
        {"id": "E2"},
        {"id": "E3"},
    ]

    count = service._import_entities(parser, 101)

    assert count == 3
    assert [len(batch) for batch in captured] == [2, 1]
    assert captured[-1] == [
        {"entity_id": "E3", "dataset_id": 101}
    ]


def test_import_empty_entities(service, repositories):
    parser = MagicMock()
    parser.parse.return_value = []

    count = service._import_entities(parser, 101)

    assert count == 0
    repositories["entity"].insert_batch.assert_not_called()


def test_import_entities_mapping_failure(service, repositories):
    service.mapper.map_entity = MagicMock(
        side_effect=ValueError("Mapping failed")
    )

    parser = MagicMock()
    parser.parse.return_value = [{"id": "E1"}]

    with pytest.raises(ValueError, match="Mapping failed"):
        service._import_entities(parser, 101)

    repositories["entity"].insert_batch.assert_not_called()


# ------------------------------------------------------------------
# Complete import workflow
# ------------------------------------------------------------------

def test_import_file_success(
    service,
    repositories,
    mock_embedding_services,
    monkeypatch,
    tmp_path,
):
    file_path = create_xml_file(tmp_path)

    parser = MagicMock()
    parser.parse_reference_values.return_value = iter([
        {"ref_id": "R1"}
    ])
    parser.parse_feature_types.return_value = iter([
        {"feature_type_id": "F1"}
    ])
    parser.parse.return_value = iter([
        {"id": "E1"},
        {"id": "E2"},
        {"id": "E3"},
    ])

    monkeypatch.setattr(
        import_service,
        "SdnXmlParser",
        MagicMock(return_value=parser),
    )

    service.mapper.map_entity = MagicMock(
        side_effect=[
            {"entity_id": "E1"},
            {"entity_id": "E2"},
            {"entity_id": "E3"},
        ]
    )

    service.import_file(str(file_path), "2026-12-01")

    repositories["dataset"].create.assert_called_once()
    repositories["reference"].create_batch.assert_called_once()
    repositories["feature_type"].create_batch.assert_called_once()
    assert repositories["entity"].insert_batch.call_count == 2
    repositories["entity"].flush_relationships.assert_called_once()

    full_embedding, name_embedding = mock_embedding_services

    full_embedding.process_dataset.assert_called_once_with(
        dataset_id=101,
        batch_size=100,
    )
    name_embedding.process_dataset.assert_called_once_with(
        dataset_id=101,
        batch_size=100,
    )

    repositories["dataset"].update_status.assert_called_once_with(
        101,
        "LOADED",
        3,
    )


def test_import_file_missing_file(service, repositories, tmp_path):
    file_path = tmp_path / "missing.xml"

    with pytest.raises(
        FileNotFoundError,
        match="OFAC XML file not found",
    ):
        service.import_file(str(file_path), "2026-12-01")

    repositories["dataset"].create.assert_not_called()


def test_dataset_creation_failure(service, repositories, tmp_path):
    file_path = create_xml_file(tmp_path)

    repositories["dataset"].create.side_effect = RuntimeError(
        "Dataset creation failed"
    )

    with pytest.raises(
        RuntimeError,
        match="Dataset creation failed",
    ):
        service.import_file(str(file_path), "2026-12-01")

    repositories["dataset"].update_status.assert_not_called()


@pytest.mark.parametrize(
    "failure_stage",
    ["reference", "feature_type", "entity", "flush"],
)
def test_import_failure_marks_dataset_failed(
    service,
    repositories,
    monkeypatch,
    tmp_path,
    failure_stage,
):
    file_path = create_xml_file(tmp_path)

    parser = MagicMock()
    parser.parse_reference_values.return_value = iter([
        {"ref_id": "R1"}
    ])
    parser.parse_feature_types.return_value = iter([
        {"feature_type_id": "F1"}
    ])
    parser.parse.return_value = iter([{"id": "E1"}])

    monkeypatch.setattr(
        import_service,
        "SdnXmlParser",
        MagicMock(return_value=parser),
    )

    service.mapper.map_entity = MagicMock(
        return_value={"entity_id": "E1"}
    )

    if failure_stage == "reference":
        repositories["reference"].create_batch.side_effect = (
            RuntimeError("Reference failed")
        )
    elif failure_stage == "feature_type":
        repositories["feature_type"].create_batch.side_effect = (
            RuntimeError("Feature type failed")
        )
    elif failure_stage == "entity":
        repositories["entity"].insert_batch.side_effect = (
            RuntimeError("Entity failed")
        )
    elif failure_stage == "flush":
        repositories["entity"].flush_relationships.side_effect = (
            RuntimeError("Flush failed")
        )

    with pytest.raises(RuntimeError):
        service.import_file(str(file_path), "2026-12-01")

    expected_entity_count = 1 if failure_stage == "flush" else 0

    repositories["dataset"].update_status.assert_called_once_with(
        101,
        "FAILED",
        expected_entity_count,
    )


@pytest.mark.parametrize(
    "embedding_service_name",
    ["EntityEmbeddingService", "EntityNameEmbeddingService"],
)
def test_embedding_failure_marks_dataset_failed(
    service,
    repositories,
    monkeypatch,
    tmp_path,
    embedding_service_name,
):
    file_path = create_xml_file(tmp_path)

    parser = MagicMock()
    parser.parse_reference_values.return_value = iter([])
    parser.parse_feature_types.return_value = iter([])
    parser.parse.return_value = iter([])

    monkeypatch.setattr(
        import_service,
        "SdnXmlParser",
        MagicMock(return_value=parser),
    )

    full_embedding = MagicMock()
    name_embedding = MagicMock()

    monkeypatch.setattr(
        import_service,
        "EntityEmbeddingService",
        MagicMock(return_value=full_embedding),
    )
    monkeypatch.setattr(
        import_service,
        "EntityNameEmbeddingService",
        MagicMock(return_value=name_embedding),
    )

    failing_service = (
        full_embedding
        if embedding_service_name == "EntityEmbeddingService"
        else name_embedding
    )

    failing_service.process_dataset.side_effect = RuntimeError(
        "Embedding failed"
    )

    with pytest.raises(RuntimeError, match="Embedding failed"):
        service.import_file(str(file_path), "2026-12-01")

    repositories["dataset"].update_status.assert_called_once_with(
        101,
        "FAILED",
        0,
    )


def test_import_failure_preserves_original_exception(
    service,
    repositories,
    monkeypatch,
    tmp_path,
):
    file_path = create_xml_file(tmp_path)

    parser = MagicMock()
    parser.parse_reference_values.side_effect = RuntimeError(
        "Original failure"
    )

    monkeypatch.setattr(
        import_service,
        "SdnXmlParser",
        MagicMock(return_value=parser),
    )

    repositories["dataset"].update_status.side_effect = RuntimeError(
        "Status update failed"
    )

    with pytest.raises(RuntimeError, match="Original failure"):
        service.import_file(str(file_path), "2026-12-01")


def test_failed_status_update_does_not_hide_import_exception(
    service,
    repositories,
    monkeypatch,
    tmp_path,
):
    file_path = create_xml_file(tmp_path)

    parser = MagicMock()
    parser.parse_reference_values.side_effect = RuntimeError(
        "Import failed"
    )

    monkeypatch.setattr(
        import_service,
        "SdnXmlParser",
        MagicMock(return_value=parser),
    )

    repositories["dataset"].update_status.side_effect = RuntimeError(
        "Status update failed"
    )

    with pytest.raises(RuntimeError, match="Import failed"):
        service.import_file(str(file_path), "2026-12-01")
