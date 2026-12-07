
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacEntitySanctionsType:
    id: str
    entity_id: str
    ref_id: Optional[str] = None
    value: Optional[str] = None
