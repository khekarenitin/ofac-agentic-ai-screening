
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacIdentityDocumentFeature:
    id: str
    identity_document_id: str
    feature_version_id: Optional[str] = None
    value: Optional[str] = None
