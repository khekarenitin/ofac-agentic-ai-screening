
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.models.ofac_name_part import OfacNamePart


@dataclass
class OfacNameTranslation:
    id: str
    name_id: str
    is_primary: Optional[str] = None
    script: Optional[str] = None
    formatted_first_name: Optional[str] = None
    formatted_last_name: Optional[str] = None
    formatted_full_name: Optional[str] = None

    name_parts: list["OfacNamePart"] = field(default_factory=list)
