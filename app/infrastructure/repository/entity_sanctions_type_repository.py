from app.infrastructure.repository.base_repository import BaseRepository


class EntitySanctionsTypeRepository(BaseRepository):
    table_name = "ofac_entity_sanctions_type"