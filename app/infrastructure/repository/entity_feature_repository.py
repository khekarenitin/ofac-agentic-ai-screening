from app.infrastructure.repository.base_repository import BaseRepository


class EntityFeatureRepository(BaseRepository):
    table_name = "ofac_entity_feature"