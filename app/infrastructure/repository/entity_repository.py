
import logging

from app.infrastructure.repository.base_repository import BaseRepository
from app.infrastructure.repository.entity_name_repository import EntityNameRepository
from app.infrastructure.repository.name_translation_repository import NameTranslationRepository
from app.infrastructure.repository.name_part_repository import NamePartRepository
from app.infrastructure.repository.entity_address_repository import EntityAddressRepository
from app.infrastructure.repository.address_translation_repository import AddressTranslationRepository
from app.infrastructure.repository.address_part_repository import AddressPartRepository
from app.infrastructure.repository.entity_feature_repository import EntityFeatureRepository
from app.infrastructure.repository.identity_document_repository import IdentityDocumentRepository
from app.infrastructure.repository.identity_document_feature_repository import IdentityDocumentFeatureRepository
from app.infrastructure.repository.entity_program_repository import EntityProgramRepository
from app.infrastructure.repository.entity_sanctions_list_repository import EntitySanctionsListRepository
from app.infrastructure.repository.entity_sanctions_type_repository import EntitySanctionsTypeRepository
from app.infrastructure.repository.entity_legal_authority_repository import EntityLegalAuthorityRepository
from app.infrastructure.repository.entity_relationship_repository import EntityRelationshipRepository

logger = logging.getLogger(__name__)


class EntityRepository(BaseRepository):

    table_name = "ofac_entity"
    id_column = "entity_id"

    def __init__(self):
        super().__init__()

        self.entity_name_repository = EntityNameRepository()
        self.name_translation_repository = NameTranslationRepository()
        self.name_part_repository = NamePartRepository()

        self.entity_address_repository = EntityAddressRepository()
        self.address_translation_repository = AddressTranslationRepository()
        self.address_part_repository = AddressPartRepository()

        self.entity_feature_repository = EntityFeatureRepository()
        self.identity_document_repository = IdentityDocumentRepository()
        self.identity_document_feature_repository = (
            IdentityDocumentFeatureRepository()
        )

        self.entity_program_repository = EntityProgramRepository()
        self.entity_sanctions_list_repository = (
            EntitySanctionsListRepository()
        )
        self.entity_sanctions_type_repository = (
            EntitySanctionsTypeRepository()
        )
        self.entity_legal_authority_repository = (
            EntityLegalAuthorityRepository()
        )
        self.entity_relationship_repository = (
            EntityRelationshipRepository()
        )

        # Relationships are deferred until all entity batches are imported.
        self.pending_relationships = []

    @staticmethod
    def _to_bool(value):
        if value is None:
            return None

        if isinstance(value, bool):
            return value

        value = str(value).strip().lower()

        if value in ("true", "1", "yes"):
            return True

        if value in ("false", "0", "no"):
            return False

        return None

    @staticmethod
    def _date_columns(date_data):
        if not date_data:
            return {
                "date_id": None,
                "from_date_begin": None,
                "from_date_end": None,
                "to_date_begin": None,
                "to_date_end": None,
                "is_approximate": None,
                "is_date_range": None
            }

        return {
            "date_id": date_data.get("id"),
            "from_date_begin": date_data.get("from_date_begin"),
            "from_date_end": date_data.get("from_date_end"),
            "to_date_begin": date_data.get("to_date_begin"),
            "to_date_end": date_data.get("to_date_end"),
            "is_approximate": EntityRepository._to_bool(
                date_data.get("is_approximate")
            ),
            "is_date_range": EntityRepository._to_bool(
                date_data.get("is_date_range")
            )
        }

    def get_by_dataset_id(self, dataset_id: int):
        query = """
            SELECT *
            FROM ofac.ofac_entity
            WHERE dataset_id = %s
        """
        return self.fetch_all(query, (dataset_id,))

    def insert_batch(self, records: list[dict]) -> int:
        if not records:
            return 0

        dataset_id = records[0]["dataset_id"]

        entity_rows = []
        child_rows = {
            "names": [],
            "name_translations": [],
            "name_parts": [],
            "addresses": [],
            "address_translations": [],
            "address_parts": [],
            "features": [],
            "identity_documents": [],
            "identity_document_features": [],
            "programs": [],
            "sanctions_lists": [],
            "sanctions_types": [],
            "legal_authorities": []
        }

        for record in records:
            entity_id = record["entity_id"]
            general_info = record.get("general_info") or {}

            entity_rows.append({
                "dataset_id": dataset_id,
                "entity_id": entity_id,
                "identity_id": general_info.get("identity_id"),
                "entity_type_ref_id": general_info.get(
                    "entity_type_ref_id"
                ),
                "living_status_ref_id": general_info.get(
                    "living_status_ref_id"
                ),
                "remarks": general_info.get("remarks"),
                "title": general_info.get("title"),
                "is_us_citizen": self._to_bool(
                    general_info.get("is_us_citizen")
                ),
                "is_us_person": self._to_bool(
                    general_info.get("is_us_person")
                )
            })

            self._map_names(record, entity_id, dataset_id, child_rows)
            self._map_addresses(record, entity_id, dataset_id, child_rows)
            self._map_features(record, entity_id, dataset_id, child_rows)
            self._map_identity_documents(
                record, entity_id, dataset_id, child_rows
            )
            self._map_sanctions(record, entity_id, dataset_id, child_rows)

            for relationship in record.get("relationships", []):
                self.pending_relationships.append({
                    "dataset_id": dataset_id,
                    "relationship_id": relationship.get("id"),
                    "entity_id": entity_id,
                    "relationship_type_ref_id": relationship.get(
                        "type_ref_id"
                    ),
                    "related_entity_id": relationship.get(
                        "related_entity_id"
                    ),
                    "related_entity_name": relationship.get(
                        "related_entity_name"
                    ),
                    "quality_ref_id": relationship.get(
                        "quality_ref_id"
                    ),
                    "comments": relationship.get("comments"),
                    "date_range_id": (
                        relationship.get("date_range") or {}
                    ).get("id"),
                    "date_from_date_begin": (
                        relationship.get("date_range") or {}
                    ).get("from_date_begin"),
                    "date_from_date_end": (
                        relationship.get("date_range") or {}
                    ).get("from_date_end"),
                    "date_to_date_begin": (
                        relationship.get("date_range") or {}
                    ).get("to_date_begin"),
                    "date_to_date_end": (
                        relationship.get("date_range") or {}
                    ).get("to_date_end"),
                    "date_is_approximate": self._to_bool(
                        (relationship.get("date_range") or {}).get(
                            "is_approximate"
                        )
                    ),
                    "date_is_date_range": self._to_bool(
                        (relationship.get("date_range") or {}).get(
                            "is_date_range"
                        )
                    )
                })

        try:
            with self.db_manager.get_connection() as connection:

                # Parent entities first.
                self.create_batch(entity_rows, connection)

                # Names, translations and name parts.
                self.entity_name_repository.create_batch(
                    child_rows["names"], connection
                )
                self.name_translation_repository.create_batch(
                    child_rows["name_translations"], connection
                )
                self.name_part_repository.create_batch(
                    child_rows["name_parts"], connection
                )

                # Addresses, translations and address parts.
                self.entity_address_repository.create_batch(
                    child_rows["addresses"], connection
                )
                self.address_translation_repository.create_batch(
                    child_rows["address_translations"], connection
                )
                self.address_part_repository.create_batch(
                    child_rows["address_parts"], connection
                )

                # Features.
                self.entity_feature_repository.create_batch(
                    child_rows["features"], connection
                )

                # Identity documents and their features.
                self.identity_document_repository.create_batch(
                    child_rows["identity_documents"], connection
                )
                self.identity_document_feature_repository.create_batch(
                    child_rows["identity_document_features"], connection
                )

                # Sanctions-related child records.
                self.entity_program_repository.create_batch(
                    child_rows["programs"], connection
                )
                self.entity_sanctions_list_repository.create_batch(
                    child_rows["sanctions_lists"], connection
                )
                self.entity_sanctions_type_repository.create_batch(
                    child_rows["sanctions_types"], connection
                )
                self.entity_legal_authority_repository.create_batch(
                    child_rows["legal_authorities"], connection
                )

            logger.info(
                "Inserted entity batch with children. "
                "dataset_id=%s, entities=%d",
                dataset_id,
                len(entity_rows)
            )

            return len(entity_rows)

        except Exception:
            logger.exception(
                "Entity batch insertion failed. dataset_id=%s",
                dataset_id
            )
            raise

    def _map_names(self, record, entity_id, dataset_id, rows):
        for name in record.get("names", []):
            name_id = name.get("id")

            rows["names"].append({
                "dataset_id": dataset_id,
                "name_id": name_id,
                "entity_id": entity_id,
                "is_primary": self._to_bool(name.get("is_primary")),
                "alias_type_ref_id": name.get("alias_type_ref_id"),
                "is_low_quality": self._to_bool(
                    name.get("is_low_quality")
                )
            })

            for translation in name.get("translations", []):
                translation_id = translation.get("id")

                rows["name_translations"].append({
                    "dataset_id": dataset_id,
                    "translation_id": translation_id,
                    "name_id": name_id,
                    "is_primary": self._to_bool(
                        translation.get("is_primary")
                    ),
                    "script_ref_id": translation.get("script_ref_id"),
                    "formatted_first_name": translation.get(
                        "formatted_first_name"
                    ),
                    "formatted_last_name": translation.get(
                        "formatted_last_name"
                    ),
                    "formatted_full_name": translation.get(
                        "formatted_full_name"
                    )
                })

                for part in translation.get("name_parts", []):
                    rows["name_parts"].append({
                        "dataset_id": dataset_id,
                        "name_part_id": part.get("id"),
                        "name_id": name_id,
                        "translation_id": translation_id,
                        "part_type_ref_id": part.get(
                            "part_type_ref_id"
                        ),
                        "part_value": part.get("value")
                    })

    def _map_addresses(self, record, entity_id, dataset_id, rows):
        for address in record.get("addresses", []):
            address_id = address.get("id")

            rows["addresses"].append({
                "dataset_id": dataset_id,
                "address_id": address_id,
                "entity_id": entity_id,
                "country_ref_id": address.get("country_ref_id")
            })

            for translation in address.get("translations", []):
                translation_id = translation.get("id")

                rows["address_translations"].append({
                    "dataset_id": dataset_id,
                    "address_translation_id": translation_id,
                    "address_id": address_id,
                    "is_primary": self._to_bool(
                        translation.get("is_primary")
                    ),
                    "script_ref_id": translation.get("script_ref_id"),
                    "country_ref_id": translation.get("country_ref_id")
                })

                for part in translation.get("address_parts", []):
                    rows["address_parts"].append({
                        "dataset_id": dataset_id,
                        "address_part_id": part.get("id"),
                        "address_id": address_id,
                        "address_translation_id": translation_id,
                        "part_type_ref_id": part.get(
                            "part_type_ref_id"
                        ),
                        "part_value": part.get("value")
                    })

    def _map_features(self, record, entity_id, dataset_id, rows):
        for feature in record.get("features", []):
            value_date = self._date_columns(
                feature.get("value_date")
            )

            rows["features"].append({
                "dataset_id": dataset_id,
                "feature_id": feature.get("id"),
                "entity_id": entity_id,
                "feature_type_id": feature.get("feature_type_id"),
                "version_id": feature.get("version_id"),
                "feature_value": feature.get("value"),
                "value_ref_id": feature.get("value_ref_id"),
                "value_date_id": value_date["date_id"],
                "value_from_date_begin": value_date["from_date_begin"],
                "value_from_date_end": value_date["from_date_end"],
                "value_to_date_begin": value_date["to_date_begin"],
                "value_to_date_end": value_date["to_date_end"],
                "value_is_approximate": value_date["is_approximate"],
                "value_is_date_range": value_date["is_date_range"],
                "is_primary": self._to_bool(feature.get("is_primary")),
                "reliability_ref_id": feature.get("reliability_ref_id"),
                "comments": feature.get("comments")
            })

    def _map_identity_documents(
        self, record, entity_id, dataset_id, rows
    ):
        for document in record.get("identity_documents", []):
            document_id = document.get("id")

            issue_date = self._date_columns(
                document.get("issue_date")
            )
            expiration_date = self._date_columns(
                document.get("expiration_date")
            )

            rows["identity_documents"].append({
                "dataset_id": dataset_id,
                "identity_document_id": document_id,
                "entity_id": entity_id,
                "document_type_ref_id": document.get("type_ref_id"),
                "name_id": document.get("name_id"),
                "name_translation_id": document.get(
                    "name_translation_id"
                ),
                "document_name": document.get("name"),
                "document_number": document.get("document_number"),
                "is_valid": self._to_bool(document.get("is_valid")),
                "issuing_authority": None,
                "issuing_location": None,
                "issuing_country_ref_id": document.get(
                    "issuing_country_ref_id"
                ),
                "issue_date_id": issue_date["date_id"],
                "issue_from_date_begin": issue_date["from_date_begin"],
                "issue_from_date_end": issue_date["from_date_end"],
                "issue_to_date_begin": issue_date["to_date_begin"],
                "issue_to_date_end": issue_date["to_date_end"],
                "issue_is_approximate": issue_date["is_approximate"],
                "issue_is_date_range": issue_date["is_date_range"],
                "expiration_date_id": expiration_date["date_id"],
                "expiration_from_date_begin": (
                    expiration_date["from_date_begin"]
                ),
                "expiration_from_date_end": (
                    expiration_date["from_date_end"]
                ),
                "expiration_to_date_begin": (
                    expiration_date["to_date_begin"]
                ),
                "expiration_to_date_end": (
                    expiration_date["to_date_end"]
                ),
                "expiration_is_approximate": (
                    expiration_date["is_approximate"]
                ),
                "expiration_is_date_range": (
                    expiration_date["is_date_range"]
                ),
                "comments": document.get("comments")
            })

            for feature in document.get("features", []):
                rows["identity_document_features"].append({
                    "dataset_id": dataset_id,
                    "id_feature_id": feature.get("id"),
                    "identity_document_id": document_id,
                    "feature_version_id": feature.get(
                        "feature_version_id"
                    ),
                    "feature_value": feature.get("value")
                })

    def _map_sanctions(self, record, entity_id, dataset_id, rows):
        for program in record.get("sanctions_programs", []):
            rows["programs"].append({
                "dataset_id": dataset_id,
                "sanctions_program_id": program.get("id"),
                "entity_id": entity_id,
                "ref_id": program.get("ref_id")
            })

        for item in record.get("sanctions_lists", []):
            rows["sanctions_lists"].append({
                "dataset_id": dataset_id,
                "sanctions_list_id": item.get("id"),
                "entity_id": entity_id,
                "ref_id": item.get("ref_id"),
                "date_published": item.get("date_published")
            })

        for item in record.get("sanctions_types", []):
            rows["sanctions_types"].append({
                "dataset_id": dataset_id,
                "sanctions_type_id": item.get("id"),
                "entity_id": entity_id,
                "ref_id": item.get("ref_id")
            })

        for item in record.get("legal_authorities", []):
            rows["legal_authorities"].append({
                "dataset_id": dataset_id,
                "legal_authority_id": item.get("id"),
                "entity_id": entity_id,
                "ref_id": item.get("ref_id")
            })

    def flush_relationships(self):
        if not self.pending_relationships:
            return 0

        try:
            with self.db_manager.get_connection() as connection:

                # Collect source and target entity IDs.
                entity_ids = {
                    entity_id
                    for relationship in self.pending_relationships
                    for entity_id in (
                        relationship.get("entity_id"),
                        relationship.get("related_entity_id")
                    )
                    if entity_id is not None
                }

                # Fetch all entities belonging to this dataset.
                query = """
                        SELECT entity_id
                        FROM ofac.ofac_entity
                        WHERE dataset_id = %s
                          AND entity_id = ANY (%s) \
                        """

                params = (
                    self.pending_relationships[0]["dataset_id"],
                    list(entity_ids)
                )

                existing_entities = self.fetch_all(
                    query,
                    params,
                    connection=connection
                )

                existing_entity_ids = {
                    row[0] for row in existing_entities
                }

                valid_relationships = []
                skipped_count = 0

                for relationship in self.pending_relationships:
                    source_id = relationship.get("entity_id")
                    related_id = relationship.get("related_entity_id")

                    source_id = (
                        int(source_id) if source_id is not None else None
                    )
                    related_id = (
                        int(related_id) if related_id is not None else None
                    )

                    source_exists = source_id in existing_entity_ids
                    related_exists = related_id in existing_entity_ids

                    if source_exists and related_exists:
                        valid_relationships.append(relationship)
                    else:
                        skipped_count += 1

                        logger.warning(
                            "Skipping unresolved entity relationship: "
                            "dataset_id=%s, relationship_id=%s, "
                            "source_entity_id=%s, related_entity_id=%s, "
                            "related_entity_name=%s, "
                            "source_exists=%s, related_exists=%s",
                            relationship.get("dataset_id"),
                            relationship.get("relationship_id"),
                            source_id,
                            related_id,
                            relationship.get("related_entity_name"),
                            source_exists,
                            related_exists
                        )

                # Insert only relationships with valid entity references.
                inserted = self.entity_relationship_repository.create_batch(
                    valid_relationships,
                    connection
                )

            logger.info(
                "Entity relationship import completed: "
                "inserted=%d, skipped=%d",
                inserted,
                skipped_count
            )

            self.pending_relationships.clear()
            return inserted

        except Exception:
            logger.exception("Failed to insert entity relationships")
            raise
