
import logging

from app.domain.models import OfacDataset
from app.infrastructure.repository.base_repository import BaseRepository

logger = logging.getLogger(__name__)


class DatasetRepository(BaseRepository):
    table_name = "ofac_dataset"
    id_column = "dataset_id"

    def create(self, dataset: OfacDataset) -> int:

        query = """
            INSERT INTO ofac.ofac_dataset (
                data_as_of,
                source_file,
                load_status,
                entity_count,
                file_checksum
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING dataset_id
        """

        try:
            result = self.fetch_one(
                query,
                (
                    dataset.data_as_of,
                    dataset.source_file,
                    dataset.status,
                    dataset.entity_count,
                    dataset.file_checksum
                )
            )

            dataset.id = result[0]

            logger.info(
                "Dataset created successfully. Dataset ID: %s",
                dataset.id
            )

            return dataset.id

        except Exception:
            logger.exception("Failed to create dataset")
            raise

    def update_status(
        self,
        dataset_id: int,
        status: str,
        entity_count: int = None
    ) -> None:

        query = """
            UPDATE ofac.ofac_dataset
            SET load_status = %s,
                entity_count = COALESCE(%s, entity_count)
            WHERE dataset_id = %s
        """

        try:
            rows_updated = self.execute_query(
                query,
                (status, entity_count, dataset_id)
            )

            if rows_updated == 0:
                raise ValueError(
                    f"Dataset not found: {dataset_id}"
                )

            logger.info(
                "Dataset %s updated. Status: %s, Entity count: %s",
                dataset_id,
                status,
                entity_count
            )

        except Exception:
            logger.exception(
                "Failed to update dataset. Dataset ID: %s",
                dataset_id
            )
            raise
