
from unittest.mock import MagicMock

import pytest

from app.infrastructure.repository import base_repository
from app.infrastructure.repository.base_repository import BaseRepository


class SampleRepository(BaseRepository):
    table_name = "test_table"


@pytest.fixture
def repository(monkeypatch):
    manager = MagicMock()
    connection = MagicMock()
    cursor = MagicMock()

    manager.get_connection.return_value.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor

    monkeypatch.setattr(base_repository, "db_manager", manager)

    return SampleRepository()


def test_repository_initializes_db_manager(repository):
    assert repository.table_name == "test_table"


def test_execute_query_success(repository, monkeypatch):
    repository.execute_query = MagicMock(return_value=1)

    result = repository.execute_query("SELECT 1")

    assert result == 1


def test_execute_query_failure(repository):
    manager = base_repository.db_manager
    manager.get_connection.side_effect = Exception("Database error")

    with pytest.raises(Exception, match="Database error"):
        repository.execute_query("SELECT 1")


def test_fetch_one_success(repository):
    expected = (101, "India")
    repository.fetch_one = MagicMock(return_value=expected)

    result = repository.fetch_one("SELECT 1")

    assert result == expected


def test_fetch_one_failure(repository):
    repository.fetch_one = MagicMock(side_effect=Exception("Database error"))

    with pytest.raises(Exception, match="Database error"):
        repository.fetch_one("SELECT 1")


def test_fetch_all_success(repository):
    expected = [(101, "India"), (102, "USA")]
    repository.fetch_all = MagicMock(return_value=expected)

    result = repository.fetch_all("SELECT 1")

    assert result == expected


def test_fetch_all_failure(repository):
    repository.fetch_all = MagicMock(side_effect=Exception("Database error"))

    with pytest.raises(Exception, match="Database error"):
        repository.fetch_all("SELECT 1")


def test_create_batch_empty_records(repository):
    assert repository.create_batch([]) == 0


def test_create_batch_without_table_name():
    class UnconfiguredRepository(BaseRepository):
        table_name = None

    repository = UnconfiguredRepository()

    with pytest.raises(
        NotImplementedError,
        match="Repository table_name is not configured"
    ):
        repository.create_batch([{"id": 1}])


def test_create_batch_inconsistent_columns(repository):
    records = [
        {"id": 1, "name": "India"},
        {"id": 2, "country": "USA"},
    ]

    with pytest.raises(ValueError):
        repository.create_batch(records)


def test_create_batch_success_with_managed_connection(repository):
    manager = base_repository.db_manager
    connection = manager.get_connection.return_value.__enter__.return_value
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.rowcount = 2

    records = [
        {"id": 1, "name": "India"},
        {"id": 2, "name": "USA"},
    ]

    result = repository.create_batch(records)

    assert result == 2
    cursor.executemany.assert_called_once()


def test_create_batch_success_with_external_connection(repository):
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.rowcount = 2

    records = [
        {"id": 1, "name": "India"},
        {"id": 2, "name": "USA"},
    ]

    result = repository.create_batch(records, connection=connection)

    assert result == 2
    cursor.executemany.assert_called_once()


def test_create_batch_failure(repository):
    manager = base_repository.db_manager
    manager.get_connection.side_effect = Exception("Insert failed")

    records = [{"id": 1, "name": "India"}]

    with pytest.raises(Exception, match="Insert failed"):
        repository.create_batch(records)


def test_get_by_id(repository):
    repository.fetch_one = MagicMock(return_value=(101, "India"))

    result = repository.get_by_id(101)

    assert result == (101, "India")

    query, params = repository.fetch_one.call_args.args

    assert query.as_string(None) == (
        'SELECT * FROM "ofac"."test_table" '
        'WHERE "id" = %s'
    )
    assert params == (101,)


def test_get_by_column(repository):
    repository.fetch_all = MagicMock(return_value=[(101, "India")])

    result = repository.get_by_column("country_name", "India")

    assert result == [(101, "India")]

    query, params = repository.fetch_all.call_args.args

    assert query.as_string(None) == (
        'SELECT * FROM "ofac"."test_table" '
        'WHERE "country_name" = %s'
    )
    assert params == ("India",)


def test_delete_by_id(repository):
    repository.execute_query = MagicMock(return_value=1)

    result = repository.delete_by_id(101)

    assert result == 1

    query, params = repository.execute_query.call_args.args

    assert query.as_string(None) == (
        'DELETE FROM "ofac"."test_table" '
        'WHERE "id" = %s'
    )
    assert params == (101,)


def test_get_by_id_uses_configured_id_column():
    class CustomIdRepository(BaseRepository):
        table_name = "test_table"
        id_column = "custom_id"

    repository = CustomIdRepository()
    repository.fetch_one = MagicMock(return_value=(101,))

    repository.get_by_id(101)

    query = repository.fetch_one.call_args.args[0]

    assert query.as_string(None) == (
        'SELECT * FROM "ofac"."test_table" '
        'WHERE "custom_id" = %s'
    )
