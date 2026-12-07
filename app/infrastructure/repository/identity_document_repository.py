from app.infrastructure.repository.base_repository import BaseRepository


class IdentityDocumentRepository(BaseRepository):
    table_name = "ofac_identity_document"