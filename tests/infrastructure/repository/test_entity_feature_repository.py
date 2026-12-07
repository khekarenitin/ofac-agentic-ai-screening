
from app.infrastructure.repository.entity_feature_repository import (
    EntityFeatureRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_feature_repository_table_name():
    repository = EntityFeatureRepository()

    assert repository.table_name == "ofac_entity_feature"


def test_entity_feature_repository_inherits_base_repository():
    assert issubclass(EntityFeatureRepository, BaseRepository)
