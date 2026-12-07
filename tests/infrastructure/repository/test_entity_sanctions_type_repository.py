from app.infrastructure.repository.entity_sanctions_type_repository import (
    EntitySanctionsTypeRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_sanctions_type_repository_table_name():
    repository = EntitySanctionsTypeRepository()
    assert repository.table_name == "ofac_entity_sanctions_type"


def test_entity_sanctions_type_repository_inherits_base_repository():
    assert issubclass(EntitySanctionsTypeRepository, BaseRepository)