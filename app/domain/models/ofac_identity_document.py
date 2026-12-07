
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

from app.domain.models.ofac_date_period import OfacDatePeriod

if TYPE_CHECKING:
    from app.domain.models.ofac_identity_document_feature import (
        OfacIdentityDocumentFeature
    )


@dataclass
class OfacIdentityDocument:
    id: str
    entity_id: str
    type: Optional[str] = None
    type_ref_id: Optional[str] = None
    name: Optional[str] = None
    name_id: Optional[str] = None
    name_translation_id: Optional[str] = None
    document_number: Optional[str] = None
    is_valid: Optional[str] = None
    issuing_country: Optional[str] = None
    issuing_country_ref_id: Optional[str] = None

    issue_date: Optional[OfacDatePeriod] = None
    expiration_date: Optional[OfacDatePeriod] = None

    comments: Optional[str] = None

    features: list["OfacIdentityDocumentFeature"] = field(
        default_factory=list
    )
