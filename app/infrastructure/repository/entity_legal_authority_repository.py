from app.infrastructure.repository.base_repository import BaseRepository


class EntityLegalAuthorityRepository(BaseRepository):
    table_name = "ofac_entity_legal_authority"