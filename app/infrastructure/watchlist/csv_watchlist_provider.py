
import logging

from app.domain.screening.watchlist_provider import WatchlistProvider
from app.infrastructure.watchlist.watchlist import search_watchlist as legacy_search_watchlist

logger = logging.getLogger(__name__)


class CsvWatchlistProvider(WatchlistProvider):

    def __init__(self, source: str = "csv"):
        self.source = source

    def search(self, name: str, country: str = "", top_n: int = 3) -> dict:
        logger.info("Searching watchlist using CSV provider")

        candidates = legacy_search_watchlist(
            name=name,
            country=country,
            top_n=top_n
        )

        return {
            "source": self.source,
            "dataset_id": None,
            "data_as_of": None,
            "candidates": candidates
        }
