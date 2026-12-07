
from app.infrastructure.repository.entity_name_repository import (
    EntityNameRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_name_repository_table_name():
    repository = EntityNameRepository()

    assert repository.table_name == "ofac_entity_name"


def test_entity_name_repository_inherits_base_repository():
    assert issubclass(EntityNameRepository, BaseRepository)
