from app.infrastructure.repository.entity_relationship_repository import (
    EntityRelationshipRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_relationship_repository_table_name():
    repository = EntityRelationshipRepository()
    assert repository.table_name == "ofac_entity_relationship"


def test_entity_relationship_repository_inherits_base_repository():
    assert issubclass(EntityRelationshipRepository, BaseRepository)