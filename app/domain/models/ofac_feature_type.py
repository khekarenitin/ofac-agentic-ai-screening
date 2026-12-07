
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacFeatureType:
    feature_type_id: str
    type: Optional[str] = None
    detail_type: Optional[str] = None
    detail_type_ref_id: Optional[str] = None
    publish_exclude: Optional[str] = None
    publish_description: Optional[str] = None
    publish_order: Optional[str] = None
