import csv
from typing import Iterator

from app.infrastructure.importer.sdn_data_parser import SdnDataParser


class SdnCSVParser(SdnDataParser):

    def parse(self) -> Iterator[dict]:

        with self.file_path.open(
            mode="r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:
                yield row