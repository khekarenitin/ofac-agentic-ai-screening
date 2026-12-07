from unittest.mock import MagicMock

from app.infrastructure.repository.feature_type_repository import (
    FeatureTypeRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_feature_type_repository_table_name():
    repository = FeatureTypeRepository()
    assert repository.table_name == "ofac_feature_type"


def test_feature_type_repository_inherits_base_repository():
    assert issubclass(FeatureTypeRepository, BaseRepository)


def test_get_by_type():
    repository = FeatureTypeRepository()
    repository.get_by_column = MagicMock(
        return_value=[{"type": "Date of Birth"}]
    )

    result = repository.get_by_type("Date of Birth")

    assert result == [{"type": "Date of Birth"}]
    repository.get_by_column.assert_called_once_with(
        "type", "Date of Birth"
    )