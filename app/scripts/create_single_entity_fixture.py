
import copy
import logging
from pathlib import Path

from lxml import etree


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIRECTORY = PROJECT_ROOT / "data" / "ofac" / "enhanced"

SOURCE_FILE = DATA_DIRECTORY / "SDN_ENHANCED.XML"

SINGLE_ENTITY_TARGET_FILE = DATA_DIRECTORY / "SDN_SINGLE_ENTITY_TEST.XML"
TWO_ENTITY_TARGET_FILE = DATA_DIRECTORY / "SDN_TWO_ENTITY_TEST.XML"

TARGET_ENTITY_IDS = {"2686", "4697"}


def local_name(element):
    if not isinstance(element.tag, str):
        return ""

    return etree.QName(element).localname


def filter_relationships(entity, included_entity_ids):
    removed_count = 0

    for relationship in list(entity.iter()):
        if local_name(relationship) != "relationship":
            continue

        related_entity_ids = [
            element.get("entityId")
            for element in relationship.iter()
            if local_name(element) == "relatedEntity"
        ]

        if (
            not related_entity_ids
            or any(
                related_id not in included_entity_ids
                for related_id in related_entity_ids
            )
        ):
            parent = relationship.getparent()

            if parent is not None:
                parent.remove(relationship)
                removed_count += 1

    # Remove empty relationships containers.
    for element in list(entity.iter()):
        if local_name(element) != "relationships":
            continue

        has_relationships = any(
            local_name(child) == "relationship"
            for child in element.iter()
            if child is not element
        )

        if not has_relationships:
            parent = element.getparent()

            if parent is not None:
                parent.remove(element)

    logger.info(
        "Entity %s: removed %d external relationships",
        entity.get("id"),
        removed_count,
    )


def create_fixture(
    include_related_entity=False,
    entity_limit=None,
):
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(
            f"Source OFAC XML not found: {SOURCE_FILE}"
        )

    if entity_limit is not None and entity_limit <= 0:
        raise ValueError("entity_limit must be greater than zero")

    if entity_limit is not None and include_related_entity:
        raise ValueError(
            "Use either entity_limit or include_related_entity, not both."
        )

    logger.info("Reading source XML: %s", SOURCE_FILE)

    parser = etree.XMLParser(
        remove_blank_text=False,
        huge_tree=True,
    )

    tree = etree.parse(str(SOURCE_FILE), parser)
    root = tree.getroot()

    entities_element = next(
        (
            child
            for child in root
            if local_name(child) == "entities"
        ),
        None,
    )

    if entities_element is None:
        raise ValueError("Could not find entities element in source XML")

    source_entities = [
        element
        for element in entities_element
        if local_name(element) == "entity"
    ]

    logger.info("Source entity count: %d", len(source_entities))

    if entity_limit is not None:
        selected_entities = source_entities[:entity_limit]

        target_file = (
            DATA_DIRECTORY
            / f"SDN_{entity_limit}_ENTITY_TEST.XML"
        )

        if len(selected_entities) != entity_limit:
            raise ValueError(
                f"Requested {entity_limit} entities, "
                f"but found only {len(selected_entities)}"
            )

    elif include_related_entity:
        entities_by_id = {
            entity.get("id"): entity
            for entity in source_entities
        }

        missing_ids = TARGET_ENTITY_IDS - entities_by_id.keys()

        if missing_ids:
            raise ValueError(
                f"Requested entity IDs not found: {missing_ids}"
            )

        selected_entities = [
            entities_by_id[entity_id]
            for entity_id in ("2686", "4697")
        ]

        target_file = TWO_ENTITY_TARGET_FILE

    else:
        entities_by_id = {
            entity.get("id"): entity
            for entity in source_entities
        }

        if "2686" not in entities_by_id:
            raise ValueError("Entity 2686 not found")

        selected_entities = [entities_by_id["2686"]]
        target_file = SINGLE_ENTITY_TARGET_FILE

    selected_ids = {
        entity.get("id")
        for entity in selected_entities
    }

    if len(selected_ids) != len(selected_entities):
        raise ValueError("Duplicate entity IDs found in fixture")

    logger.info("Selected entities: %d", len(selected_entities))

    # Deep-copy selected entities before modifying the source tree.
    fixture_entities = [
        copy.deepcopy(entity)
        for entity in selected_entities
    ]

    # Filter relationships against the selected entity IDs.
    for entity in fixture_entities:
        filter_relationships(entity, selected_ids)

    # Remove all original entity elements.
    for entity in list(entities_element):
        if local_name(entity) == "entity":
            entities_element.remove(entity)

    # Add only the selected entities.
    for entity in fixture_entities:
        entities_element.append(entity)

    # Preserve the original root, metadata, namespaces and attributes.
    tree.write(
        str(target_file),
        encoding="UTF-8",
        xml_declaration=True,
        pretty_print=True,
    )

    logger.info("Fixture generated successfully")
    logger.info("Output file: %s", target_file)
    logger.info("Entity count: %d", len(fixture_entities))

    return target_file


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    create_fixture(entity_limit=1200)
