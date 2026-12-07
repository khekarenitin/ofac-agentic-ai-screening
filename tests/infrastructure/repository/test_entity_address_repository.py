
from app.infrastructure.repository.entity_address_repository import (
    EntityAddressRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_address_repository_table_name():
    repository = EntityAddressRepository()

    assert repository.table_name == "ofac_entity_address"


def test_entity_address_repository_inherits_base_repository():
    assert issubclass(EntityAddressRepository, BaseRepository)
