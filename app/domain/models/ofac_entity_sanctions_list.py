
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacEntitySanctionsList:
    id: str
    entity_id: str
    ref_id: Optional[str] = None
    value: Optional[str] = None
    date_published: Optional[str] = None
