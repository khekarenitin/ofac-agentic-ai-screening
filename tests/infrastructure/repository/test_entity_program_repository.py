from app.infrastructure.repository.entity_program_repository import (
    EntityProgramRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_entity_program_repository_table_name():
    repository = EntityProgramRepository()
    assert repository.table_name == "ofac_entity_program"


def test_entity_program_repository_inherits_base_repository():
    assert issubclass(EntityProgramRepository, BaseRepository)