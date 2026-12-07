from abc import ABC, abstractmethod
from typing import Generic, TypeVar

T = TypeVar("T")


class Repository(ABC, Generic[T]):

    @abstractmethod
    def create_batch(self, records: list[dict]) -> int:
        pass

    @abstractmethod
    def get_by_id(self, entity_id: int):
        pass

    @abstractmethod
    def delete_by_id(self, entity_id: int) -> int:
        pass