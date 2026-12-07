import logging

from app.infrastructure.mapper.sdn_data_mapper import SdnDataMapper
from app.infrastructure.utils.xml_utils import XmlUtils

logger = logging.getLogger(__name__)

class SdnXmlMapper(SdnDataMapper):

    NAMESPACE = (
        "https://sanctionslistservice.ofac.treas.gov/api/"
        "PublicationPreview/exports/ENHANCED_XML"
    )

    def map_sanctions_lists(self, entity):

        sanctions_lists = entity.find(
            f"{{{self.NAMESPACE}}}sanctionsLists"
        )

        results = []

        if sanctions_lists is not None:
            for sanctions_list in sanctions_lists.findall(
                f"{{{self.NAMESPACE}}}sanctionsList"
            ):
                results.append({
                    "id": sanctions_list.get("id"),
                    "ref_id": sanctions_list.get("refId"),
                    "value": (
                        sanctions_list.text.strip()
                        if sanctions_list.text
                        else None
                    ),
                    "date_published": sanctions_list.get("datePublished")
                })

        return results

    def map_general_info(self, entity):
        general_info = entity.find(
            f"{{{self.NAMESPACE}}}generalInfo"
        )

        if general_info is None:
            return None

        result = {
            "identity_id": XmlUtils.get_text(general_info, "identityId"),
            "entity_type": XmlUtils.get_text(general_info, "entityType"),
            "entity_type_ref_id": XmlUtils.get_attribute(
                general_info, "entityType", "refId"
            ),
            "living_status": XmlUtils.get_text(general_info, "livingStatus"),
            "living_status_ref_id": XmlUtils.get_attribute(
                general_info, "livingStatus", "refId"
            ),
            "remarks": XmlUtils.get_text(general_info, "remarks"),
            "title": XmlUtils.get_text(general_info, "title"),
            "is_us_citizen": XmlUtils.get_text(general_info, "isUsCitizen"),
            "is_us_person": XmlUtils.get_text(general_info, "isUsPerson")
        }

        return result


    def map_sanctions_programs(self, entity):
        sanctions_programs = entity.find(
            f"{{{self.NAMESPACE}}}sanctionsPrograms"
        )

        results = []

        if sanctions_programs is not None:
            for program in sanctions_programs.findall(
                f"{{{self.NAMESPACE}}}sanctionsProgram"
            ):
                result = {
                    "id": program.get("id"),
                    "ref_id": program.get("refId"),
                    "value": (
                        program.text.strip()
                        if program.text
                        else None
                    )
                }

                results.append(result)

        return results

    def map_sanctions_types(self, entity):
        sanctions_types = entity.find(
            f"{{{self.NAMESPACE}}}sanctionsTypes"
        )

        results = []

        if sanctions_types is not None:
            for sanctions_type in sanctions_types.findall(
                    f"{{{self.NAMESPACE}}}sanctionsType"
            ):
                result = {
                    "id": sanctions_type.get("id"),
                    "ref_id": sanctions_type.get("refId"),
                    "value": (
                        sanctions_type.text.strip()
                        if sanctions_type.text
                        else None
                    )
                }

                results.append(result)

        return results

    def map_legal_authorities(self, entity):
        legal_authorities = entity.find(
            f"{{{self.NAMESPACE}}}legalAuthorities"
        )

        results = []

        if legal_authorities is not None:
            for authority in legal_authorities.findall(
                    f"{{{self.NAMESPACE}}}legalAuthority"
            ):
                result = {
                    "id": authority.get("id"),
                    "ref_id": authority.get("refId"),
                    "value": (
                        authority.text.strip()
                        if authority.text
                        else None
                    )
                }

                results.append(result)

        return results

    def map_names(self, entity):
        names = entity.find(
            f"{{{self.NAMESPACE}}}names"
        )

        results = []

        if names is not None:
            for name in names.findall(
                    f"{{{self.NAMESPACE}}}name"
            ):
                result = {
                    "id": name.get("id"),
                    "is_primary": XmlUtils.get_text(name, "isPrimary"),
                    "alias_type": XmlUtils.get_text(name, "aliasType"),
                    "alias_type_ref_id": XmlUtils.get_attribute(
                        name, "aliasType", "refId"
                    ),
                    "is_low_quality": XmlUtils.get_text(name, "isLowQuality"),
                    "translations": self.map_name_translations(name)
                }

                results.append(result)

        return results

    def map_name_translations(self, name):
        translations = name.find(
            f"{{{self.NAMESPACE}}}translations"
        )

        results = []

        if translations is not None:
            for translation in translations.findall(
                    f"{{{self.NAMESPACE}}}translation"
            ):
                result = {
                    "id": translation.get("id"),
                    "is_primary": XmlUtils.get_text(translation, "isPrimary"),
                    "script": XmlUtils.get_text(translation, "script"),
                    "script_ref_id": XmlUtils.get_attribute(
                        translation, "script", "refId"
                    ),
                    "formatted_first_name": XmlUtils.get_text(
                        translation, "formattedFirstName"
                    ),
                    "formatted_last_name": XmlUtils.get_text(
                        translation, "formattedLastName"
                    ),
                    "formatted_full_name": XmlUtils.get_text(
                        translation, "formattedFullName"
                    ),
                    "name_parts": self.map_name_parts(translation)
                }

                results.append(result)

        return results

    def map_name_parts(self, translation):
        name_parts = translation.find(
            f"{{{self.NAMESPACE}}}nameParts"
        )

        results = []

        if name_parts is not None:
            for name_part in name_parts.findall(
                    f"{{{self.NAMESPACE}}}namePart"
            ):
                result = {
                    "id": name_part.get("id"),
                    "type": XmlUtils.get_text(name_part, "type"),
                    "part_type_ref_id": XmlUtils.get_attribute(
                        name_part, "type", "refId"
                    ),
                    "value": XmlUtils.get_text(name_part, "value")
                }

                results.append(result)

        return results

    def map_addresses(self, entity):
        addresses = entity.find(
            f"{{{self.NAMESPACE}}}addresses"
        )

        results = []

        if addresses is not None:
            for address in addresses.findall(
                    f"{{{self.NAMESPACE}}}address"
            ):
                result = {
                    "id": address.get("id"),
                    "country": XmlUtils.get_text(address, "country"),
                    "country_ref_id": XmlUtils.get_attribute(
                        address, "country", "refId"
                    ),
                    "translations": self.map_address_translations(address)
                }

                results.append(result)

        return results

    def map_address_translations(self, address):
        translations = address.find(
            f"{{{self.NAMESPACE}}}translations"
        )

        results = []

        if translations is not None:
            for translation in translations.findall(
                    f"{{{self.NAMESPACE}}}translation"
            ):
                result = {
                    "id": translation.get("id"),
                    "is_primary": XmlUtils.get_text(
                        translation, "isPrimary"
                    ),
                    "script": XmlUtils.get_text(
                        translation, "script"
                    ),
                    "script_ref_id": XmlUtils.get_attribute(
                        translation, "script", "refId"
                    ),
                    "country": XmlUtils.get_text(
                        translation, "country"
                    ),
                    "country_ref_id": XmlUtils.get_attribute(
                        translation, "country", "refId"
                    ),
                    "address_parts": self.map_address_parts(translation)
                }

                results.append(result)

        return results

    def map_address_parts(self, translation):
        address_parts = translation.find(
            f"{{{self.NAMESPACE}}}addressParts"
        )

        results = []

        if address_parts is not None:
            for address_part in address_parts.findall(
                    f"{{{self.NAMESPACE}}}addressPart"
            ):
                result = {
                    "id": address_part.get("id"),
                    "type": XmlUtils.get_text(
                        address_part, "type"
                    ),
                    "part_type_ref_id": XmlUtils.get_attribute(
                        address_part, "type", "refId"
                    ),
                    "value": XmlUtils.get_text(
                        address_part, "value"
                    )
                }

                results.append(result)

        return results

    def map_features(self, entity):
        features = entity.find(
            f"{{{self.NAMESPACE}}}features"
        )

        results = []

        if features is not None:
            for feature in features.findall(
                    f"{{{self.NAMESPACE}}}feature"
            ):
                feature_type = feature.find(
                    f"{{{self.NAMESPACE}}}type"
                )

                result = {
                    "id": feature.get("id"),
                    "feature_type": (
                        feature_type.text.strip()
                        if feature_type is not None and feature_type.text
                        else None
                    ),
                    "feature_type_id": (
                        feature_type.get("featureTypeId")
                        if feature_type is not None
                        else None
                    ),
                    "version_id": XmlUtils.get_text(feature, "versionId"),
                    "value": XmlUtils.get_text(feature, "value"),
                    "value_ref_id": XmlUtils.get_text(feature, "valueRefId"),
                    "value_date": self.map_date_period(feature, "valueDate"),
                    "is_primary": XmlUtils.get_text(feature, "isPrimary"),
                    "reliability": XmlUtils.get_text(feature, "reliability"),
                    "reliability_ref_id": XmlUtils.get_attribute(
                        feature, "reliability", "refId"
                    ),
                    "comments": XmlUtils.get_text(feature, "comments")
                }

                results.append(result)

        return results

    def map_identity_documents(self, entity):
        identity_documents = entity.find(
            f"{{{self.NAMESPACE}}}identityDocuments"
        )

        results = []

        if identity_documents is not None:
            for document in identity_documents.findall(
                    f"{{{self.NAMESPACE}}}identityDocument"
            ):
                result = {
                    "id": document.get("id"),
                    "type": XmlUtils.get_text(document, "type"),
                    "type_ref_id": XmlUtils.get_attribute(
                        document, "type", "refId"
                    ),
                    "name": XmlUtils.get_text(document, "name"),
                    "name_id": XmlUtils.get_attribute(
                        document, "name", "nameId"
                    ),
                    "name_translation_id": XmlUtils.get_attribute(
                        document, "name", "nameTranslationId"
                    ),
                    "document_number": XmlUtils.get_text(
                        document, "documentNumber"
                    ),
                    "is_valid": XmlUtils.get_text(document, "isValid"),
                    "issuing_country": XmlUtils.get_text(
                        document, "issuingCountry"
                    ),
                    "issuing_country_ref_id": XmlUtils.get_attribute(
                        document, "issuingCountry", "refId"
                    ),
                    "issue_date": self.map_date_period(
                        document, "issueDate"
                    ),
                    "expiration_date": self.map_date_period(
                        document, "expirationDate"
                    ),
                    "comments": XmlUtils.get_text(document, "comments"),
                    "features": self.map_identity_document_features(document)
                }

                results.append(result)

        return results

    def map_date_period(self, parent, element_name):
        date_element = parent.find(
            f"{{{self.NAMESPACE}}}{element_name}"
        )

        if date_element is None:
            return None

        result = {
            "id": date_element.get("id"),
            "from_date_begin": XmlUtils.get_text(
                date_element, "fromDateBegin"
            ),
            "from_date_end": XmlUtils.get_text(
                date_element, "fromDateEnd"
            ),
            "to_date_begin": XmlUtils.get_text(
                date_element, "toDateBegin"
            ),
            "to_date_end": XmlUtils.get_text(
                date_element, "toDateEnd"
            ),
            "is_approximate": XmlUtils.get_text(
                date_element, "isApproximate"
            ),
            "is_date_range": XmlUtils.get_text(
                date_element, "isDateRange"
            )
        }

        return result

    def map_identity_document_features(self, document):
        id_features = document.find(
            f"{{{self.NAMESPACE}}}idFeatures"
        )

        results = []

        if id_features is not None:
            for feature in id_features.findall(
                    f"{{{self.NAMESPACE}}}idFeature"
            ):
                result = {
                    "id": feature.get("id"),
                    "feature_version_id": feature.get("featureVersionId"),
                    "value": (
                        feature.text.strip()
                        if feature.text is not None
                        else None
                    )
                }

                results.append(result)

        return results

    def map_relationships(self, entity):
        relationships = entity.find(
            f"{{{self.NAMESPACE}}}relationships"
        )

        results = []

        if relationships is not None:
            for relationship in relationships.findall(
                    f"{{{self.NAMESPACE}}}relationship"
            ):
                related_entity = relationship.find(
                    f"{{{self.NAMESPACE}}}relatedEntity"
                )

                result = {
                    "id": relationship.get("id"),
                    "type": XmlUtils.get_text(relationship, "type"),
                    "type_ref_id": XmlUtils.get_attribute(
                        relationship, "type", "refId"
                    ),
                    "related_entity_name": (
                        related_entity.text.strip()
                        if related_entity is not None
                           and related_entity.text
                        else None
                    ),
                    "related_entity_id": (
                        related_entity.get("entityId")
                        if related_entity is not None
                        else None
                    ),
                    "quality": XmlUtils.get_text(relationship, "quality"),
                    "quality_ref_id": XmlUtils.get_attribute(
                        relationship, "quality", "refId"
                    ),
                    "date_range": self.map_date_period(
                        relationship, "dateRange"
                    ),
                    "comments": XmlUtils.get_text(
                        relationship, "comments"
                    )
                }

                results.append(result)

        return results

    def map_entity(self, source_record):
        entity_id = source_record.get("id")
        logger.debug("Mapping entity: %s", entity_id)

        entity = source_record

        entity_data = {
            "entity_id": source_record.get("id"),
            "general_info": self.map_general_info(source_record),
            "sanctions_lists": self.map_sanctions_lists(source_record),
            "sanctions_programs": self.map_sanctions_programs(source_record),
            "sanctions_types" : self.map_sanctions_types(source_record),
            "legal_authorities" : self.map_legal_authorities(source_record),
            "names": self.map_names(source_record),
            "addresses": self.map_addresses(source_record),
            "features": self.map_features(source_record),
            "identity_documents": self.map_identity_documents(source_record),
            "relationships": self.map_relationships(source_record)
        }
        logger.debug("Completed mapping entity: %s", entity_id)
        return entity_data
