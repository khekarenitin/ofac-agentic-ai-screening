from app.infrastructure.repository.entity_sanctions_list_repository import (
    EntitySanctionsListRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_sanctions_list_repository_table_name():
    repository = EntitySanctionsListRepository()
    assert repository.table_name == "ofac_entity_sanctions_list"


def test_entity_sanctions_list_repository_inherits_base_repository():
    assert issubclass(EntitySanctionsListRepository, BaseRepository)