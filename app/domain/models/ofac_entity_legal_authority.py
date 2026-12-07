
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacEntityLegalAuthority:
    id: str
    entity_id: str
    ref_id: Optional[str] = None
    value: Optional[str] = None
