
from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.identity_document_repository import (
    IdentityDocumentRepository,
)


def test_identity_document_repository_table_name():
    repository = IdentityDocumentRepository()

    assert repository.table_name == "ofac_identity_document"


def test_identity_document_repository_inherits_base_repository():
    assert issubclass(IdentityDocumentRepository, BaseRepository)
