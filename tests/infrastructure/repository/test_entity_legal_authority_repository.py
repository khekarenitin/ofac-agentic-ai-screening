
from app.infrastructure.repository.entity_legal_authority_repository import (
    EntityLegalAuthorityRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_legal_authority_repository_table_name():
    repository = EntityLegalAuthorityRepository()

    assert repository.table_name == "ofac_entity_legal_authority"


def test_entity_legal_authority_repository_inherits_base_repository():
    assert issubclass(EntityLegalAuthorityRepository, BaseRepository)
