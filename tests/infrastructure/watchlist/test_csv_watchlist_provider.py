
from unittest.mock import patch

import pytest

from app.infrastructure.watchlist.csv_watchlist_provider import (
    CsvWatchlistProvider,
)


def test_search_calls_legacy_search_with_correct_arguments():
    candidates = [{"entry_id": 100, "listed_name": "HIZBALLAH"}]

    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        return_value=candidates,
    ) as mock_search:

        provider = CsvWatchlistProvider()
        result = provider.search(
            name="HIZBALLAH",
            country="Lebanon",
            top_n=5,
        )

    mock_search.assert_called_once_with(
        name="HIZBALLAH",
        country="Lebanon",
        top_n=5,
    )
    assert result["candidates"] == candidates


def test_search_returns_expected_response_structure():
    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        return_value=[],
    ):
        result = CsvWatchlistProvider().search("UNKNOWN")

    assert result == {
        "source": "csv",
        "dataset_id": None,
        "data_as_of": None,
        "candidates": [],
    }


def test_search_preserves_legacy_candidates():
    candidates = [
        {"entry_id": 100, "name_score": 95.0},
        {"entry_id": 200, "name_score": 85.0},
    ]

    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        return_value=candidates,
    ):
        result = CsvWatchlistProvider().search("HIZBALLAH")

    assert result["candidates"] is candidates
    assert len(result["candidates"]) == 2


def test_custom_source_is_preserved():
    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        return_value=[],
    ):
        result = CsvWatchlistProvider(
            source="csv_fallback"
        ).search("HIZBALLAH")

    assert result["source"] == "csv_fallback"


def test_search_uses_default_arguments():
    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        return_value=[],
    ) as mock_search:

        CsvWatchlistProvider().search("HIZBALLAH")

    mock_search.assert_called_once_with(
        name="HIZBALLAH",
        country="",
        top_n=3,
    )


def test_legacy_search_exception_is_propagated():
    with patch(
        "app.infrastructure.watchlist.csv_watchlist_provider."
        "legacy_search_watchlist",
        side_effect=RuntimeError("CSV search failed"),
    ):
        with pytest.raises(RuntimeError, match="CSV search failed"):
            CsvWatchlistProvider().search("HIZBALLAH")
