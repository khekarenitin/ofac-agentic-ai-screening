
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.models.ofac_address_translation import OfacAddressTranslation


@dataclass
class OfacEntityAddress:
    id: str
    entity_id: str
    country: Optional[str] = None
    country_ref_id: Optional[str] = None

    translations: list["OfacAddressTranslation"] = field(default_factory=list)
