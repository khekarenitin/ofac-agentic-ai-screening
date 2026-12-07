
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.infrastructure.repository.dataset_repository import DatasetRepository


@pytest.fixture
def repository():
    return DatasetRepository()


@pytest.fixture
def dataset():
    return SimpleNamespace(
        id=None,
        data_as_of="2026-12-01",
        source_file="sdn.xml",
        status="LOADING",
        entity_count=0,
        file_checksum="abc123",
    )


def test_create_dataset_success(repository, dataset):
    repository.fetch_one = MagicMock(return_value=(101,))

    result = repository.create(dataset)

    assert result == 101
    assert dataset.id == 101

    query, params = repository.fetch_one.call_args.args

    assert "INSERT INTO ofac.ofac_dataset" in query
    assert params == (
        dataset.data_as_of,
        dataset.source_file,
        dataset.status,
        dataset.entity_count,
        dataset.file_checksum,
    )


def test_create_dataset_failure(repository, dataset):
    repository.fetch_one = MagicMock(
        side_effect=RuntimeError("Database insert failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Database insert failed",
    ):
        repository.create(dataset)

    assert dataset.id is None


def test_update_status_success(repository):
    repository.execute_query = MagicMock(return_value=1)

    repository.update_status(
        dataset_id=101,
        status="LOADED",
        entity_count=150,
    )

    query, params = repository.execute_query.call_args.args

    assert "UPDATE ofac.ofac_dataset" in query
    assert "COALESCE(%s, entity_count)" in query
    assert params == ("LOADED", 150, 101)


def test_update_status_without_entity_count(repository):
    repository.execute_query = MagicMock(return_value=1)

    repository.update_status(
        dataset_id=101,
        status="FAILED",
    )

    _, params = repository.execute_query.call_args.args

    assert params == ("FAILED", None, 101)


def test_update_status_dataset_not_found(repository):
    repository.execute_query = MagicMock(return_value=0)

    with pytest.raises(
        ValueError,
        match="Dataset not found: 101",
    ):
        repository.update_status(
            dataset_id=101,
            status="LOADED",
            entity_count=150,
        )


def test_update_status_database_failure(repository):
    repository.execute_query = MagicMock(
        side_effect=RuntimeError("Database update failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Database update failed",
    ):
        repository.update_status(
            dataset_id=101,
            status="LOADED",
            entity_count=150,
        )
