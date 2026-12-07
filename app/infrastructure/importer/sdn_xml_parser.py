
import copy
import logging
from typing import Iterator

from lxml import etree

from app.infrastructure.importer.sdn_data_parser import SdnDataParser
from app.infrastructure.utils.xml_utils import XmlUtils

logger = logging.getLogger(__name__)


class SdnXmlParser(SdnDataParser):

    NAMESPACE = (
        "https://sanctionslistservice.ofac.treas.gov/api/"
        "PublicationPreview/exports/ENHANCED_XML"
    )

    def parse(self) -> Iterator[etree._Element]:
        logger.debug("Starting OFAC XML parsing")

        entity_tag = f"{{{self.NAMESPACE}}}entity"

        context = etree.iterparse(
            str(self.file_path),
            events=("end",),
            tag=entity_tag,
        )

        for _, element in context:
            entity_id = element.get("id")

            logger.debug("Parsed entity: %s", entity_id)

            # Return an independent copy so that clearing the original
            # element does not invalidate elements retained by consumers.
            yield copy.deepcopy(element)

            # Clear the original element to keep streaming memory usage low.
            element.clear()

            while element.getprevious() is not None:
                del element.getparent()[0]

        logger.debug("Finished OFAC XML parsing")

    def parse_reference_values(self):
        logger.debug("Starting reference values parsing")

        tag = f"{{{self.NAMESPACE}}}referenceValue"

        context = etree.iterparse(
            str(self.file_path),
            events=("end",),
            tag=tag
        )

        for _, element in context:
            record = {
                "ref_id": element.get("refId"),
                "reference_type": XmlUtils.get_text(element, "type"),
                "reference_value": XmlUtils.get_text(element, "value"),
                "code": XmlUtils.get_text(element, "code"),
                "iso_code": XmlUtils.get_text(element, "isoCode"),
                "advanced_xml_offset": XmlUtils.get_text(
                    element, "advancedXmlOffset"
                )
            }

            yield record

            element.clear()

            while element.getprevious() is not None:
                del element.getparent()[0]

        logger.debug("Finished reference values parsing")

    def parse_feature_types(self):
        logger.debug("Starting feature types parsing")

        tag = f"{{{self.NAMESPACE}}}featureType"

        context = etree.iterparse(
            str(self.file_path),
            events=("end",),
            tag=tag
        )

        for _, element in context:
            detail_type = element.find(
                f"{{{self.NAMESPACE}}}detailType"
            )

            record = {
                "feature_type_id": element.get("featureTypeId"),
                "feature_type": XmlUtils.get_text(element, "type"),
                "detail_type_ref_id": (
                    detail_type.get("refId")
                    if detail_type is not None
                    else None
                ),
                "publish_exclude": XmlUtils.get_text(
                    element, "publishExclude"
                ),
                "publish_description": XmlUtils.get_text(
                    element, "publishDescription"
                ),
                "publish_order": XmlUtils.get_text(
                    element, "publishOrder"
                )
            }

            yield record

            element.clear()

            while element.getprevious() is not None:
                del element.getparent()[0]

        logger.debug("Finished feature types parsing")

    def parse_publication_info(self):
        logger.debug("Starting publication info parsing")

        tag = f"{{{self.NAMESPACE}}}publicationInfo"

        context = etree.iterparse(
            str(self.file_path),
            events=("end",),
            tag=tag
        )

        for _, element in context:
            record = {
                "data_as_of": XmlUtils.get_text(element, "dataAsOf"),
                "filters": XmlUtils.get_text(element, "filters")
            }

            yield record

            element.clear()

        logger.debug("Finished publication info parsing")

    def parse_metadata(self):
        logger.debug("Starting metadata parsing")

        metadata = {
            "publication_info": next(
                self.parse_publication_info(), None
            ),
            "reference_values": list(
                self.parse_reference_values()
            ),
            "feature_types": list(
                self.parse_feature_types()
            )
        }

        logger.info(
            "Metadata parsed: %d reference values, %d feature types",
            len(metadata["reference_values"]),
            len(metadata["feature_types"])
        )

        logger.debug("Finished metadata parsing")

        return metadata

    def traverse_xml(self, element, level=0):
        indent = "  " * level

        element_name = etree.QName(element).localname
        element_id = element.get("id")
        attributes = dict(element.attrib)
        value = element.text.strip() if element.text else None

        # Preserve the diagnostic output expected by existing callers/tests.
        output = (
            f"{indent}{element_name} | ID: {element_id} "
            f"| Attributes: {attributes} | Value: {value}"
        )

        print(output)

        logger.debug(output)

        for child in element:
            self.traverse_xml(child, level + 1)
