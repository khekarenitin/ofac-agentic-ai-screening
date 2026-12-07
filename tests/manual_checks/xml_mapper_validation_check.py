
import logging
from collections import Counter

from app.infrastructure.importer.sdn_xml_parser import SdnXmlParser
from app.infrastructure.mapper.sdn_xml_mapper import SdnXmlMapper
from app.infrastructure.config.logging_config import configure_logging

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

XML_FILE = (
    PROJECT_ROOT
    / "data"
    / "ofac"
    / "enhanced"
    / "SDN_ENHANCED.XML"
)

logger = logging.getLogger(__name__)


def validate_mapper():

    configure_logging()

    parser = SdnXmlParser(XML_FILE)
    mapper = SdnXmlMapper()

    parsed_entities = 0
    mapped_entities = 0
    failed_entities = []

    entities_with_data = Counter()
    total_records = Counter()
    nested_records = Counter()
    date_periods = Counter()

    logger.info("Starting full XML mapper validation")

    for entity in parser.parse():

        parsed_entities += 1
        entity_id = entity.get("id")

        try:
            result = mapper.map_entity(entity)

            mapped_entities += 1

            # Check general information
            if result["general_info"] is not None:
                entities_with_data["general_info"] += 1

            # Check repeating sections
            sections = [
                "sanctions_lists",
                "sanctions_programs",
                "sanctions_types",
                "legal_authorities",
                "names",
                "addresses",
                "features",
                "identity_documents",
                "relationships"
            ]

            for section in sections:

                records = result.get(section, [])

                if records:
                    entities_with_data[section] += 1
                    total_records[section] += len(records)

            # Count nested records
            for name in result["names"]:
                nested_records["name_translations"] += len(
                    name["translations"]
                )

                for translation in name["translations"]:
                    nested_records["name_parts"] += len(
                        translation["name_parts"]
                    )

            for address in result["addresses"]:
                nested_records["address_translations"] += len(
                    address["translations"]
                )

                for translation in address["translations"]:
                    nested_records["address_parts"] += len(
                        translation["address_parts"]
                    )

            for document in result["identity_documents"]:
                nested_records["identity_document_features"] += len(
                    document["features"]
                )

            # Counter for date_periods
            for document in result["identity_documents"]:

                if document["issue_date"] is not None:
                    date_periods["issue_date"] += 1

                if document["expiration_date"] is not None:
                    date_periods["expiration_date"] += 1

            for relationship in result["relationships"]:

                if relationship["date_range"] is not None:
                    date_periods["relationship_date_range"] += 1

            # Log progress every 1000 entities
            if parsed_entities % 1000 == 0:
                logger.info(
                    "Progress: parsed=%d, mapped=%d, failed=%d",
                    parsed_entities,
                    mapped_entities,
                    len(failed_entities)
                )

        except Exception:
            failed_entities.append(entity_id)

            logger.exception(
                "Mapping failed for entity ID: %s",
                entity_id
            )

    logger.info("XML mapper validation completed")

    print("\n========== VALIDATION SUMMARY ==========")

    print("Total entities parsed :", parsed_entities)
    print("Successfully mapped   :", mapped_entities)
    print("Failed mappings       :", len(failed_entities))

    print("\n========== ENTITY SECTION COUNTS ==========")
    for section, count in entities_with_data.items():
        print(f"{section:25}: {count}")

    print("\n========== TOTAL RECORD COUNTS ==========")
    for section, count in total_records.items():
        print(f"{section:25}: {count}")

    print("\n========== NESTED RECORD COUNTS ==========")
    for section, count in nested_records.items():
        print(f"{section:30}: {count}")

    print("\n========== DATE PERIOD COUNTS ==========")
    for section, count in date_periods.items():
        print(f"{section:30}: {count}")

    if failed_entities:
        print("\n========== FAILED ENTITY IDs ==========")
        print(failed_entities[:20])

    print("\n==========================================")


if __name__ == "__main__":
    validate_mapper()
