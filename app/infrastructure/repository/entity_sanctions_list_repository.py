from app.infrastructure.repository.base_repository import BaseRepository


class EntitySanctionsListRepository(BaseRepository):
    table_name = "ofac_entity_sanctions_list"