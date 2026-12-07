
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacNamePart:
    id: str
    translation_id: str
    type: Optional[str] = None
    value: Optional[str] = None
