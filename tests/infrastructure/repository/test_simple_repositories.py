
from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.address_part_repository import (
    AddressPartRepository,
)
from app.infrastructure.repository.address_translation_repository import (
    AddressTranslationRepository,
)


def test_address_part_repository_table_name():
    assert AddressPartRepository.table_name == "ofac_address_part"


def test_address_translation_repository_table_name():
    assert (
        AddressTranslationRepository.table_name
        == "ofac_address_translation"
    )


def test_address_part_repository_inherits_base_repository():
    assert issubclass(AddressPartRepository, BaseRepository)


def test_address_translation_repository_inherits_base_repository():
    assert issubclass(AddressTranslationRepository, BaseRepository)
