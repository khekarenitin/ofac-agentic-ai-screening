from app.infrastructure.repository.base_repository import BaseRepository


class EntityNameRepository(BaseRepository):
    table_name = "ofac_entity_name"