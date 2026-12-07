
from unittest.mock import MagicMock

from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.reference_value_repository import (
    ReferenceValueRepository,
)


def test_reference_value_repository_table_name():
    repository = ReferenceValueRepository()

    assert repository.table_name == "ofac_reference_value"


def test_reference_value_repository_inherits_base_repository():
    assert issubclass(ReferenceValueRepository, BaseRepository)


def test_get_by_reference_type():
    repository = ReferenceValueRepository()
    repository.get_by_column = MagicMock(return_value={"id": 1})

    result = repository.get_by_reference_type("COUNTRY")

    repository.get_by_column.assert_called_once_with(
        "reference_type", "COUNTRY"
    )
    assert result == {"id": 1}
