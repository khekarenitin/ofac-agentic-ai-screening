from app.infrastructure.repository.base_repository import BaseRepository


class EntityRelationshipRepository(BaseRepository):
    table_name = "ofac_entity_relationship"