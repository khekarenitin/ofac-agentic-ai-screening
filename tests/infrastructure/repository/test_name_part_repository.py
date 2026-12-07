
from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.name_part_repository import NamePartRepository


def test_name_part_repository_table_name():
    repository = NamePartRepository()

    assert repository.table_name == "ofac_name_part"


def test_name_part_repository_inherits_base_repository():
    assert issubclass(NamePartRepository, BaseRepository)
