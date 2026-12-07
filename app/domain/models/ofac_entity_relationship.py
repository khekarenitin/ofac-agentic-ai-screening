
from dataclasses import dataclass
from typing import Optional

from app.domain.models.ofac_date_period import OfacDatePeriod


@dataclass
class OfacEntityRelationship:
    id: str
    entity_id: str
    type: Optional[str] = None
    type_ref_id: Optional[str] = None
    related_entity_name: Optional[str] = None
    related_entity_id: Optional[str] = None
    quality: Optional[str] = None

    date_range: Optional[OfacDatePeriod] = None

    comments: Optional[str] = None
