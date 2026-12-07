
import logging
from pathlib import Path
from collections import defaultdict

from app.infrastructure.importer.sdn_xml_parser import SdnXmlParser
from app.infrastructure.mapper.sdn_xml_mapper import SdnXmlMapper

logging.basicConfig(level=logging.INFO)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
XML_FILE = (
    PROJECT_ROOT / "data" / "ofac" / "enhanced" / "SDN_ENHANCED.XML"
)


def main():

    parser = SdnXmlParser(XML_FILE)
    mapper = SdnXmlMapper()

    # Load metadata reference IDs
    metadata = parser.parse_metadata()

    reference_ids = {
        item["ref_id"]
        for item in metadata["reference_values"]
    }

    feature_type_ids = {
        item["feature_type_id"]
        for item in metadata["feature_types"]
    }

    invalid_refs = defaultdict(list)

    def validate_ref(ref_id, valid_ids, field_name, entity_id):

        if ref_id and ref_id not in valid_ids:
            invalid_refs[field_name].append({
                "entity_id": entity_id,
                "invalid_ref_id": ref_id
            })

    total_entities = 0

    for entity in parser.parse():

        mapped = mapper.map_entity(entity)
        entity_id = mapped["entity_id"]

        total_entities += 1

        # 1. General info
        validate_ref(
            mapped["general_info"]["entity_type_ref_id"],
            reference_ids,
            "entity_type_ref_id",
            entity_id
        )

        # 2. Sanctions lists
        for item in mapped["sanctions_lists"]:
            validate_ref(
                item["ref_id"],
                reference_ids,
                "sanctions_list.ref_id",
                entity_id
            )

        # 3. Sanctions programs
        for item in mapped["sanctions_programs"]:
            validate_ref(
                item["ref_id"],
                reference_ids,
                "sanctions_program.ref_id",
                entity_id
            )

        # 4. Sanctions types
        for item in mapped["sanctions_types"]:
            validate_ref(
                item["ref_id"],
                reference_ids,
                "sanctions_type.ref_id",
                entity_id
            )

        # 5. Legal authorities
        for item in mapped["legal_authorities"]:
            validate_ref(
                item["ref_id"],
                reference_ids,
                "legal_authority.ref_id",
                entity_id
            )

        # 6. Addresses
        for address in mapped["addresses"]:

            validate_ref(
                address["country_ref_id"],
                reference_ids,
                "address.country_ref_id",
                entity_id
            )

            for translation in address["translations"]:
                validate_ref(
                    translation["country_ref_id"],
                    reference_ids,
                    "address_translation.country_ref_id",
                    entity_id
                )

        # 7. Features
        for feature in mapped["features"]:

            validate_ref(
                feature["feature_type_id"],
                feature_type_ids,
                "feature.feature_type_id",
                entity_id
            )

            validate_ref(
                feature["value_ref_id"],
                reference_ids,
                "feature.value_ref_id",
                entity_id
            )

        # 8. Identity documents
        for document in mapped["identity_documents"]:

            validate_ref(
                document["type_ref_id"],
                reference_ids,
                "identity_document.type_ref_id",
                entity_id
            )

            validate_ref(
                document["issuing_country_ref_id"],
                reference_ids,
                "identity_document.issuing_country_ref_id",
                entity_id
            )

        # 9. Relationships
        for relationship in mapped["relationships"]:
            validate_ref(
                relationship["type_ref_id"],
                reference_ids,
                "relationship.type_ref_id",
                entity_id
            )

        if total_entities % 1000 == 0:
            logging.info("Validated %d entities", total_entities)

    # Print results
    print("\nREFERENCE VALIDATION SUMMARY")
    print("----------------------------")
    print("Total entities:", total_entities)

    total_invalid = sum(
        len(records) for records in invalid_refs.values()
    )

    print("Total invalid references:", total_invalid)

    for field_name, records in invalid_refs.items():
        print(f"\n{field_name}: {len(records)} invalid references")
        print("Examples:", records[:5])


if __name__ == "__main__":
    main()
