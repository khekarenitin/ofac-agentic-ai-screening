
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacDatePeriod:
    id: Optional[str] = None
    from_date_begin: Optional[str] = None
    from_date_end: Optional[str] = None
    to_date_begin: Optional[str] = None
    to_date_end: Optional[str] = None
    is_approximate: Optional[str] = None
    is_date_range: Optional[str] = None
