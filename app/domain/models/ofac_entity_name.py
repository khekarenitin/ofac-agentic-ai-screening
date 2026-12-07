
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.models.ofac_name_translation import OfacNameTranslation


@dataclass
class OfacEntityName:
    id: str
    entity_id: str
    is_primary: Optional[str] = None
    alias_type: Optional[str] = None
    is_low_quality: Optional[str] = None

    translations: list["OfacNameTranslation"] = field(default_factory=list)
