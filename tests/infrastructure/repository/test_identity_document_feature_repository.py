from app.infrastructure.repository.identity_document_feature_repository import (
    IdentityDocumentFeatureRepository,
)
from app.infrastructure.repository.base_repository import BaseRepository


def test_identity_document_feature_repository_table_name():
    repository = IdentityDocumentFeatureRepository()
    assert repository.table_name == "ofac_identity_document_feature"


def test_identity_document_feature_repository_inherits_base_repository():
    assert issubclass(IdentityDocumentFeatureRepository, BaseRepository)