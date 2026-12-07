from app.infrastructure.repository.base_repository import BaseRepository


class NameTranslationRepository(BaseRepository):
    table_name = "ofac_name_translation"