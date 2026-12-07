
import logging
from pathlib import Path
from typing import Any, Iterable

from app.domain.models import OfacDataset
from app.infrastructure.database.connection import db_manager
from app.infrastructure.importer.embeddings.entity_embedding_service import EntityEmbeddingService
from app.infrastructure.importer.embeddings.entity_name_embedding_service import EntityNameEmbeddingService
from app.infrastructure.importer.sdn_xml_parser import SdnXmlParser
from app.infrastructure.mapper.sdn_xml_mapper import SdnXmlMapper

logger = logging.getLogger(__name__)


class SdnImportService:

    def __init__(
        self,
        dataset_repository,
        reference_value_repository,
        feature_type_repository,
        entity_repository,
        batch_size: int = 500,
    ):
        if batch_size <= 0:
            raise ValueError("batch_size must be greater than zero")

        self.dataset_repository = dataset_repository
        self.reference_value_repository = reference_value_repository
        self.feature_type_repository = feature_type_repository
        self.entity_repository = entity_repository
        self.batch_size = batch_size

        self.mapper = SdnXmlMapper()

    def import_file(self, file_path: str, data_as_of):

        file_path = Path(file_path)

        if not file_path.is_file():
            raise FileNotFoundError(
                f"OFAC XML file not found: {file_path}"
            )

        dataset_id = None
        entity_count = 0

        try:
            logger.info("Starting OFAC import: %s", file_path)

            # 1. Create dataset
            dataset = OfacDataset(
                data_as_of=data_as_of,
                source_file=file_path.name
            )
            dataset_id = self.dataset_repository.create(dataset)
            logger.info(
                "Dataset created successfully. dataset_id=%s",
                dataset_id
            )
            parser = SdnXmlParser(file_path)

            # 2. Import reference values
            reference_count = self._import_reference_values(
                parser.parse_reference_values(),
                dataset_id
            )
            logger.info("Imported reference values: %d", reference_count)

            # 3. Import feature types
            feature_type_count = self._import_feature_types(
                parser.parse_feature_types(),
                dataset_id
            )
            logger.info("Imported feature types: %d", feature_type_count)

            # 4. Import entities and relationships
            entity_count = self._import_entities(parser, dataset_id)
            self.entity_repository.flush_relationships()

            # 5. Generate full-document embeddings
            logger.info(
                "Starting full-document embeddings. dataset_id=%s",
                dataset_id
            )
            EntityEmbeddingService(db_manager.pool).process_dataset(
                dataset_id=dataset_id,
                batch_size=100
            )
            logger.info(
                "Finished full-document embeddings. dataset_id=%s",
                dataset_id
            )

            # 6. Generate name and alias embeddings
            logger.info(
                "Starting name and alias embeddings. dataset_id=%s",
                dataset_id
            )
            EntityNameEmbeddingService().process_dataset(
                dataset_id=dataset_id,
                batch_size=100
            )
            logger.info(
                "Finished name and alias embeddings. dataset_id=%s",
                dataset_id
            )

            # 7. Mark dataset as completed
            self.dataset_repository.update_status(
                dataset_id,
                "LOADED",
                entity_count
            )
            logger.info(
                "OFAC import completed. dataset_id=%s, entities=%d",
                dataset_id,
                entity_count
            )
            return dataset_id

        except Exception:
            logger.exception(
                "OFAC import failed. dataset_id=%s, file=%s",
                dataset_id,
                file_path
            )
            if dataset_id is not None:
                try:
                    self.dataset_repository.update_status(
                        dataset_id,
                        "FAILED",
                        entity_count
                    )
                except Exception:
                    logger.exception(
                        "Failed to update dataset status. dataset_id=%s",
                        dataset_id
                    )

            raise

    def _import_reference_values(
        self,
        records: Iterable[dict[str, Any]],
        dataset_id: int
    ) -> int:

        return self._insert_batches(
            records,
            self.reference_value_repository,
            dataset_id,
            "reference values"
        )

    def _import_feature_types(
        self,
        records: Iterable[dict[str, Any]],
        dataset_id: int
    ) -> int:

        return self._insert_batches(
            records,
            self.feature_type_repository,
            dataset_id,
            "feature types"
        )

    def _import_entities(self, parser, dataset_id: int) -> int:
        batch = []
        total_count = 0

        for source_record in parser.parse():

            mapped_entity = self.mapper.map_entity(source_record)
            mapped_entity["dataset_id"] = dataset_id
            batch.append(mapped_entity)

            if len(batch) >= self.batch_size:
                self.entity_repository.insert_batch(batch)
                total_count += len(batch)
                logger.info(
                    "Imported entity batch. batch_size=%d, total=%d",
                    len(batch),
                    total_count
                )
                batch.clear()

        # Insert remaining records
        if batch:
            self.entity_repository.insert_batch(batch)
            total_count += len(batch)
            logger.info(
                "Imported final entity batch. batch_size=%d, total=%d",
                len(batch),
                total_count
            )

        return total_count

    def _insert_batches(
        self,
        records: Iterable[dict[str, Any]],
        repository,
        dataset_id: int,
        record_type: str
    ) -> int:

        batch = []
        total_count = 0

        for record in records:
            record["dataset_id"] = dataset_id
            batch.append(record)

            if len(batch) >= self.batch_size:
                repository.create_batch(batch)

                total_count += len(batch)
                batch.clear()

        # Insert remaining records
        if batch:
            repository.create_batch(batch)
            total_count += len(batch)

        logger.info(
            "Imported %s: %d records",
            record_type,
            total_count
        )
        return total_count
