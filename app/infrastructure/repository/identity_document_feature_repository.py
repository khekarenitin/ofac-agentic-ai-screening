from app.infrastructure.repository.base_repository import BaseRepository


class IdentityDocumentFeatureRepository(BaseRepository):
    table_name = "ofac_identity_document_feature"