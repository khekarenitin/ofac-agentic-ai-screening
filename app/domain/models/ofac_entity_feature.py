
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacEntityFeature:
    id: str
    entity_id: str
    feature_type: Optional[str] = None
    feature_type_id: Optional[str] = None
    version_id: Optional[str] = None
    value: Optional[str] = None
    value_ref_id: Optional[str] = None
    value_date: Optional[str] = None
    is_primary: Optional[str] = None
    reliability: Optional[str] = None
    comments: Optional[str] = None
