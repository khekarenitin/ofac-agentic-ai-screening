
import logging
from time import perf_counter

from app.infrastructure.config import config
from app.infrastructure.watchlist.csv_watchlist_provider import CsvWatchlistProvider
from app.infrastructure.watchlist.postgres_watchlist_provider import (
    PostgresWatchlistProvider,
    DatabaseUnavailableError
)

logger = logging.getLogger(__name__)


def search_watchlist(name: str, country: str = "", top_n: int = 3) -> dict:
    start_time = perf_counter()
    backend = config.WATCHLIST_BACKEND.lower()

    logger.debug("Searching watchlist using backend: %s", backend)

    try:
        if backend == "csv":
            result = CsvWatchlistProvider(source="csv").search(
                name, country, top_n
            )

            logger.info(
                "CSV watchlist search completed. Duration: %.4fs",
                perf_counter() - start_time,
            )
            return result

        if backend != "postgres":
            raise ValueError(
                f"Unsupported WATCHLIST_BACKEND: {backend}"
            )

        postgres_provider = PostgresWatchlistProvider()

        try:
            result = postgres_provider.search(name, country, top_n)

            logger.info(
                "PostgreSQL watchlist search completed. Duration: %.4fs",
                perf_counter() - start_time,
            )
            return result

        except DatabaseUnavailableError:
            if not config.WATCHLIST_FALLBACK_TO_CSV:
                raise

            logger.warning(
                "PostgreSQL unavailable. Falling back to CSV watchlist."
            )

            result = CsvWatchlistProvider(
                source="csv_fallback"
            ).search(name, country, top_n)

            logger.info(
                "CSV fallback watchlist search completed. "
                "Duration: %.4fs",
                perf_counter() - start_time,
            )
            return result

    except Exception:
        logger.exception(
            "Watchlist search failed. Backend: %s | Duration: %.4fs",
            backend,
            perf_counter() - start_time,
        )
        raise
