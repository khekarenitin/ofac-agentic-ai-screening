from app.infrastructure.repository.base_repository import BaseRepository


class NamePartRepository(BaseRepository):
    table_name = "ofac_name_part"