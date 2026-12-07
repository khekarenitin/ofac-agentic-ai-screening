
from pathlib import Path

from app.infrastructure.importer.sdn_xml_parser import SdnXmlParser
from app.infrastructure.config.logging_config import configure_logging


PROJECT_ROOT = Path(__file__).resolve().parents[1]

XML_FILE = (
    PROJECT_ROOT
    / "data"
    / "ofac"
    / "enhanced"
    / "SDN_ENHANCED.XML"
)


def main():
    configure_logging()

    parser = SdnXmlParser(XML_FILE)

    # 1. Test metadata parsing
    print("\n--- METADATA PARSING ---")

    metadata = parser.parse_metadata()

    print("Publication Info:", metadata["publication_info"])
    print("Reference Values:", len(metadata["reference_values"]))
    print("Feature Types:", len(metadata["feature_types"]))

    assert metadata["publication_info"] is not None
    assert len(metadata["reference_values"]) > 0
    assert len(metadata["feature_types"]) > 0

    # 2. Test entity parsing
    print("\n--- ENTITY PARSING ---")

    entity_count = 0

    for entity in parser.parse():
        entity_count += 1

        if entity_count == 1:
            print("First Entity ID:", entity.get("id"))

            print("Available Sections:")

            for section in entity:
                section_name = section.tag.split("}")[-1]
                print("  ", section_name)

            break

    assert entity_count == 1

    print("\nParser smoke test completed successfully.")


if __name__ == "__main__":
    main()
