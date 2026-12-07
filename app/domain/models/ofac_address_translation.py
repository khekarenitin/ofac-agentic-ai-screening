
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.models.ofac_address_part import OfacAddressPart


@dataclass
class OfacAddressTranslation:
    id: str
    address_id: str
    is_primary: Optional[str] = None
    script: Optional[str] = None
    country: Optional[str] = None
    country_ref_id: Optional[str] = None

    address_parts: list["OfacAddressPart"] = field(default_factory=list)
