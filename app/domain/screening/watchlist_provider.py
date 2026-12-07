
from abc import ABC, abstractmethod


class WatchlistProvider(ABC):

    @abstractmethod
    def search(self, name: str, country: str = "", top_n: int = 3) -> dict:
        """
        Return:
        {
            "source": str,
            "dataset_id": int | None,
            "data_as_of": str | None,
            "candidates": list
        }
        """
        raise NotImplementedError
