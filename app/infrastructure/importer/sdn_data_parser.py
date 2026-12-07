from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterator

class SdnDataParser(ABC):

    def __init__(self, file_path: Path):
        self.file_path = Path(file_path)

        if not file_path.exists():
            raise FileNotFoundError(f'SDN File {file_path} does not exist')

        if not file_path.is_file():
            raise ValueError (f'SDN File {file_path} is not a file')

    @abstractmethod
    def parse(self) -> Iterator[dict]:
        """ Parse the SDN data and create normalized records """
        pass



