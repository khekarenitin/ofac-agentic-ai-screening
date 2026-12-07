
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacReferenceValue:
    ref_id: str
    type: Optional[str] = None
    value: Optional[str] = None
    code: Optional[str] = None
    iso_code: Optional[str] = None
    advanced_xml_offset: Optional[str] = None
