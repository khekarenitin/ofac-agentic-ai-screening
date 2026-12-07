
from unittest.mock import patch

import pytest

from app.infrastructure.watchlist.watchlist_factory import search_watchlist
from app.infrastructure.watchlist.postgres_watchlist_provider import (
    DatabaseUnavailableError,
)


@pytest.fixture
def config():
    with patch(
        "app.infrastructure.watchlist.watchlist_factory.config"
    ) as mock_config:
        yield mock_config


def test_selects_postgres_backend(config):
    config.WATCHLIST_BACKEND = "postgres"

    expected = {
        "source": "postgres",
        "candidates": [{"entry_id": 100}],
    }

    with patch(
        "app.infrastructure.watchlist.watchlist_factory."
        "PostgresWatchlistProvider"
    ) as provider_class:
        provider_class.return_value.search.return_value = expected

        result = search_watchlist("HIZBALLAH", "Lebanon", 5)

    provider_class.return_value.search.assert_called_once_with(
        "HIZBALLAH", "Lebanon", 5
    )
    assert result == expected


def test_selects_csv_backend(config):
    config.WATCHLIST_BACKEND = "csv"

    expected = {
        "source": "csv",
        "candidates": [],
    }

    with patch(
        "app.infrastructure.watchlist.watchlist_factory."
        "CsvWatchlistProvider"
    ) as provider_class:
        provider_class.return_value.search.return_value = expected

        result = search_watchlist("HIZBALLAH", "Lebanon", 5)

    provider_class.assert_called_once_with(source="csv")
    provider_class.return_value.search.assert_called_once_with(
        "HIZBALLAH", "Lebanon", 5
    )
    assert result == expected


def test_falls_back_to_csv_when_postgres_unavailable(config):
    config.WATCHLIST_BACKEND = "postgres"
    config.WATCHLIST_FALLBACK_TO_CSV = True

    expected = {
        "source": "csv_fallback",
        "candidates": [],
    }

    with (
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "PostgresWatchlistProvider"
        ) as postgres_class,
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "CsvWatchlistProvider"
        ) as csv_class,
    ):
        postgres_class.return_value.search.side_effect = (
            DatabaseUnavailableError("Database unavailable")
        )
        csv_class.return_value.search.return_value = expected

        result = search_watchlist("HIZBALLAH", "Lebanon", 5)

    csv_class.assert_called_once_with(source="csv_fallback")
    csv_class.return_value.search.assert_called_once_with(
        "HIZBALLAH", "Lebanon", 5
    )
    assert result == expected


def test_raises_when_postgres_unavailable_and_fallback_disabled(config):
    config.WATCHLIST_BACKEND = "postgres"
    config.WATCHLIST_FALLBACK_TO_CSV = False

    with (
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "PostgresWatchlistProvider"
        ) as postgres_class,
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "CsvWatchlistProvider"
        ) as csv_class,
    ):
        postgres_class.return_value.search.side_effect = (
            DatabaseUnavailableError("Database unavailable")
        )

        with pytest.raises(DatabaseUnavailableError):
            search_watchlist("HIZBALLAH")

        csv_class.assert_not_called()


def test_rejects_unsupported_backend(config):
    config.WATCHLIST_BACKEND = "oracle"

    with pytest.raises(
        ValueError,
        match="Unsupported WATCHLIST_BACKEND: oracle",
    ):
        search_watchlist("HIZBALLAH")


def test_does_not_fallback_for_unexpected_postgres_error(config):
    config.WATCHLIST_BACKEND = "postgres"
    config.WATCHLIST_FALLBACK_TO_CSV = True

    with (
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "PostgresWatchlistProvider"
        ) as postgres_class,
        patch(
            "app.infrastructure.watchlist.watchlist_factory."
            "CsvWatchlistProvider"
        ) as csv_class,
    ):
        postgres_class.return_value.search.side_effect = (
            RuntimeError("Unexpected search error")
        )

        with pytest.raises(RuntimeError, match="Unexpected search error"):
            search_watchlist("HIZBALLAH")

        csv_class.assert_not_called()


def test_backend_selection_is_case_insensitive(config):
    config.WATCHLIST_BACKEND = "POSTGRES"

    with patch(
        "app.infrastructure.watchlist.watchlist_factory."
        "PostgresWatchlistProvider"
    ) as provider_class:
        provider_class.return_value.search.return_value = {
            "source": "postgres"
        }

        result = search_watchlist("HIZBALLAH")

    assert result == {"source": "postgres"}
    provider_class.return_value.search.assert_called_once_with(
        "HIZBALLAH", "", 3
    )
