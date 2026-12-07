from app.infrastructure.repository.base_repository import BaseRepository


class EntityAddressRepository(BaseRepository):
    table_name = "ofac_entity_address"