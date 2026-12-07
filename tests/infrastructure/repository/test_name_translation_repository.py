
from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.name_translation_repository import (
    NameTranslationRepository,
)


def test_name_translation_repository_table_name():
    repository = NameTranslationRepository()

    assert repository.table_name == "ofac_name_translation"


def test_name_translation_repository_inherits_base_repository():
    assert issubclass(NameTranslationRepository, BaseRepository)
