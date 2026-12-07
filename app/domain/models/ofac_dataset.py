
from dataclasses import dataclass
from typing import Optional


@dataclass
class OfacDataset:
    id: Optional[int] = None
    data_as_of: Optional[str] = None
    source_file: Optional[str] = None
    status: str = "LOADING"
    entity_count: Optional[int] = None
    file_checksum: Optional[str] = None
