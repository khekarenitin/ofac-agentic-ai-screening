from app.infrastructure.repository.base_repository import BaseRepository


class AddressTranslationRepository(BaseRepository):
    table_name = "ofac_address_translation"