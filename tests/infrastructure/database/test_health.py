
from unittest.mock import MagicMock, patch

from app.infrastructure.database.health import check_database_health


def create_database_connection(result=(1,)):
    connection = MagicMock()
    cursor = MagicMock()

    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = cursor
    cursor.fetchone.return_value = result

    return connection, cursor


def test_check_database_health_success():
    connection, cursor = create_database_connection((1,))

    with patch(
        "app.infrastructure.database.health.db_manager.get_connection"
    ) as mock_get_connection:
        mock_get_connection.return_value.__enter__.return_value = connection

        result = check_database_health()

    assert result is True
    cursor.execute.assert_called_once_with("SELECT 1")
    cursor.fetchone.assert_called_once()


def test_check_database_health_unexpected_result():
    connection, cursor = create_database_connection((2,))

    with patch(
        "app.infrastructure.database.health.db_manager.get_connection"
    ) as mock_get_connection:
        mock_get_connection.return_value.__enter__.return_value = connection

        result = check_database_health()

    assert result is False
    cursor.execute.assert_called_once_with("SELECT 1")


def test_check_database_health_connection_exception():
    with patch(
        "app.infrastructure.database.health.db_manager.get_connection",
        side_effect=Exception("Database unavailable"),
    ):
        result = check_database_health()

    assert result is False


def test_check_database_health_query_exception():
    connection, cursor = create_database_connection()

    cursor.execute.side_effect = Exception("Query failed")

    with patch(
        "app.infrastructure.database.health.db_manager.get_connection"
    ) as mock_get_connection:
        mock_get_connection.return_value.__enter__.return_value = connection

        result = check_database_health()

    assert result is False
