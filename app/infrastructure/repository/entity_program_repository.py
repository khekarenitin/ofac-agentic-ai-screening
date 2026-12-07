from app.infrastructure.repository.base_repository import BaseRepository


class EntityProgramRepository(BaseRepository):
    table_name = "ofac_entity_program"