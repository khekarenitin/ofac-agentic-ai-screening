
import pytest
from lxml import etree

from app.infrastructure.mapper.sdn_xml_mapper import SdnXmlMapper


NAMESPACE = SdnXmlMapper.NAMESPACE


@pytest.fixture
def mapper():
    return SdnXmlMapper()


def xml_element(content):
    return etree.fromstring(
        f'<entity xmlns="{NAMESPACE}">{content}</entity>'
    )


# ------------------------------------------------------------------
# Sanctions metadata
# ------------------------------------------------------------------

def test_map_sanctions_lists(mapper):
    entity = xml_element("""
        <sanctionsLists>
            <sanctionsList id="1" refId="10"
                           datePublished="2026-01-01">SDN List</sanctionsList>
            <sanctionsList id="2" refId="20">Consolidated List</sanctionsList>
        </sanctionsLists>
    """)

    result = mapper.map_sanctions_lists(entity)

    assert result == [
        {
            "id": "1",
            "ref_id": "10",
            "value": "SDN List",
            "date_published": "2026-01-01",
        },
        {
            "id": "2",
            "ref_id": "20",
            "value": "Consolidated List",
            "date_published": None,
        },
    ]


def test_map_sanctions_lists_empty(mapper):
    assert mapper.map_sanctions_lists(xml_element("")) == []


def test_map_sanctions_programs(mapper):
    entity = xml_element("""
        <sanctionsPrograms>
            <sanctionsProgram id="1" refId="P1">IRAN</sanctionsProgram>
        </sanctionsPrograms>
    """)

    assert mapper.map_sanctions_programs(entity) == [
        {"id": "1", "ref_id": "P1", "value": "IRAN"}
    ]


def test_map_sanctions_programs_empty(mapper):
    assert mapper.map_sanctions_programs(xml_element("")) == []


def test_map_sanctions_types(mapper):
    entity = xml_element("""
        <sanctionsTypes>
            <sanctionsType id="1" refId="T1">Blocking</sanctionsType>
        </sanctionsTypes>
    """)

    assert mapper.map_sanctions_types(entity) == [
        {"id": "1", "ref_id": "T1", "value": "Blocking"}
    ]


def test_map_sanctions_types_empty(mapper):
    assert mapper.map_sanctions_types(xml_element("")) == []


def test_map_legal_authorities(mapper):
    entity = xml_element("""
        <legalAuthorities>
            <legalAuthority id="1" refId="L1">Executive Order</legalAuthority>
        </legalAuthorities>
    """)

    assert mapper.map_legal_authorities(entity) == [
        {"id": "1", "ref_id": "L1", "value": "Executive Order"}
    ]


def test_map_legal_authorities_empty(mapper):
    assert mapper.map_legal_authorities(xml_element("")) == []


# ------------------------------------------------------------------
# General information
# ------------------------------------------------------------------

def test_map_general_info(mapper):
    entity = xml_element("""
        <generalInfo>
            <identityId>12345</identityId>
            <entityType refId="1">Individual</entityType>
            <livingStatus refId="2">Alive</livingStatus>
            <remarks>Test remarks</remarks>
            <title>Director</title>
            <isUsCitizen>false</isUsCitizen>
            <isUsPerson>true</isUsPerson>
        </generalInfo>
    """)

    assert mapper.map_general_info(entity) == {
        "identity_id": "12345",
        "entity_type": "Individual",
        "entity_type_ref_id": "1",
        "living_status": "Alive",
        "living_status_ref_id": "2",
        "remarks": "Test remarks",
        "title": "Director",
        "is_us_citizen": "false",
        "is_us_person": "true",
    }


def test_map_general_info_missing(mapper):
    assert mapper.map_general_info(xml_element("")) is None


def test_map_general_info_optional_fields(mapper):
    entity = xml_element("<generalInfo><identityId>123</identityId></generalInfo>")

    result = mapper.map_general_info(entity)

    assert result["identity_id"] == "123"
    assert result["entity_type"] is None
    assert result["entity_type_ref_id"] is None
    assert result["remarks"] is None


# ------------------------------------------------------------------
# Names and translations
# ------------------------------------------------------------------

def test_map_names_with_translations_and_parts(mapper):
    entity = xml_element("""
        <names>
            <name id="N1">
                <isPrimary>true</isPrimary>
                <aliasType refId="A1">Primary Name</aliasType>
                <isLowQuality>false</isLowQuality>
                <translations>
                    <translation id="T1">
                        <isPrimary>true</isPrimary>
                        <script refId="S1">Latin</script>
                        <formattedFirstName>John</formattedFirstName>
                        <formattedLastName>Smith</formattedLastName>
                        <formattedFullName>John Smith</formattedFullName>
                        <nameParts>
                            <namePart id="NP1">
                                <type refId="PT1">First Name</type>
                                <value>John</value>
                            </namePart>
                        </nameParts>
                    </translation>
                </translations>
            </name>
        </names>
    """)

    result = mapper.map_names(entity)

    assert result == [{
        "id": "N1",
        "is_primary": "true",
        "alias_type": "Primary Name",
        "alias_type_ref_id": "A1",
        "is_low_quality": "false",
        "translations": [{
            "id": "T1",
            "is_primary": "true",
            "script": "Latin",
            "script_ref_id": "S1",
            "formatted_first_name": "John",
            "formatted_last_name": "Smith",
            "formatted_full_name": "John Smith",
            "name_parts": [{
                "id": "NP1",
                "type": "First Name",
                "part_type_ref_id": "PT1",
                "value": "John",
            }],
        }],
    }]


def test_map_names_empty(mapper):
    assert mapper.map_names(xml_element("")) == []


def test_map_name_translations_empty(mapper):
    name = xml_element("<name id='N1'/>")

    assert mapper.map_name_translations(name) == []


def test_map_name_parts_empty(mapper):
    translation = xml_element("<translation id='T1'/>")

    assert mapper.map_name_parts(translation) == []


# ------------------------------------------------------------------
# Addresses and address parts
# ------------------------------------------------------------------

def test_map_addresses_with_translations_and_parts(mapper):
    entity = xml_element("""
        <addresses>
            <address id="A1">
                <country refId="C1">India</country>
                <translations>
                    <translation id="AT1">
                        <isPrimary>true</isPrimary>
                        <script refId="S1">Latin</script>
                        <country refId="C1">India</country>
                        <addressParts>
                            <addressPart id="AP1">
                                <type refId="PT1">City</type>
                                <value>Mumbai</value>
                            </addressPart>
                        </addressParts>
                    </translation>
                </translations>
            </address>
        </addresses>
    """)

    assert mapper.map_addresses(entity) == [{
        "id": "A1",
        "country": "India",
        "country_ref_id": "C1",
        "translations": [{
            "id": "AT1",
            "is_primary": "true",
            "script": "Latin",
            "script_ref_id": "S1",
            "country": "India",
            "country_ref_id": "C1",
            "address_parts": [{
                "id": "AP1",
                "type": "City",
                "part_type_ref_id": "PT1",
                "value": "Mumbai",
            }],
        }],
    }]


def test_map_addresses_empty(mapper):
    assert mapper.map_addresses(xml_element("")) == []


def test_map_address_translations_empty(mapper):
    address = xml_element("<address id='A1'/>")

    assert mapper.map_address_translations(address) == []


def test_map_address_parts_empty(mapper):
    translation = xml_element("<translation id='T1'/>")

    assert mapper.map_address_parts(translation) == []


# ------------------------------------------------------------------
# Features
# ------------------------------------------------------------------

def test_map_features(mapper):
    entity = xml_element("""
        <features>
            <feature id="F1">
                <type featureTypeId="FT1">Date of Birth</type>
                <versionId>V1</versionId>
                <value>1990-01-01</value>
                <valueRefId>VR1</valueRefId>
                <valueDate id="D1">
                    <fromDateBegin>1990-01-01</fromDateBegin>
                    <isApproximate>false</isApproximate>
                </valueDate>
                <isPrimary>true</isPrimary>
                <reliability refId="R1">High</reliability>
                <comments>Verified</comments>
            </feature>
        </features>
    """)

    result = mapper.map_features(entity)

    assert result == [{
        "id": "F1",
        "feature_type": "Date of Birth",
        "feature_type_id": "FT1",
        "version_id": "V1",
        "value": "1990-01-01",
        "value_ref_id": "VR1",
        "value_date": {
            "id": "D1",
            "from_date_begin": "1990-01-01",
            "from_date_end": None,
            "to_date_begin": None,
            "to_date_end": None,
            "is_approximate": "false",
            "is_date_range": None,
        },
        "is_primary": "true",
        "reliability": "High",
        "reliability_ref_id": "R1",
        "comments": "Verified",
    }]


def test_map_features_missing_optional_fields(mapper):
    entity = xml_element("""
        <features>
            <feature id="F1"/>
        </features>
    """)

    result = mapper.map_features(entity)

    assert result == [{
        "id": "F1",
        "feature_type": None,
        "feature_type_id": None,
        "version_id": None,
        "value": None,
        "value_ref_id": None,
        "value_date": None,
        "is_primary": None,
        "reliability": None,
        "reliability_ref_id": None,
        "comments": None,
    }]


def test_map_features_empty(mapper):
    assert mapper.map_features(xml_element("")) == []


# ------------------------------------------------------------------
# Identity documents and date periods
# ------------------------------------------------------------------

def test_map_identity_documents(mapper):
    entity = xml_element("""
        <identityDocuments>
            <identityDocument id="ID1">
                <type refId="DT1">Passport</type>
                <name nameId="N1" nameTranslationId="NT1">John Smith</name>
                <documentNumber>ABC123</documentNumber>
                <isValid>true</isValid>
                <issuingCountry refId="C1">India</issuingCountry>
                <issueDate id="D1">
                    <fromDateBegin>2020-01-01</fromDateBegin>
                </issueDate>
                <expirationDate id="D2">
                    <toDateEnd>2030-01-01</toDateEnd>
                </expirationDate>
                <comments>Document comment</comments>
                <idFeatures>
                    <idFeature id="IF1" featureVersionId="FV1">ABC</idFeature>
                </idFeatures>
            </identityDocument>
        </identityDocuments>
    """)

    assert mapper.map_identity_documents(entity) == [{
        "id": "ID1",
        "type": "Passport",
        "type_ref_id": "DT1",
        "name": "John Smith",
        "name_id": "N1",
        "name_translation_id": "NT1",
        "document_number": "ABC123",
        "is_valid": "true",
        "issuing_country": "India",
        "issuing_country_ref_id": "C1",
        "issue_date": {
            "id": "D1",
            "from_date_begin": "2020-01-01",
            "from_date_end": None,
            "to_date_begin": None,
            "to_date_end": None,
            "is_approximate": None,
            "is_date_range": None,
        },
        "expiration_date": {
            "id": "D2",
            "from_date_begin": None,
            "from_date_end": None,
            "to_date_begin": None,
            "to_date_end": "2030-01-01",
            "is_approximate": None,
            "is_date_range": None,
        },
        "comments": "Document comment",
        "features": [{
            "id": "IF1",
            "feature_version_id": "FV1",
            "value": "ABC",
        }],
    }]


def test_map_identity_documents_empty(mapper):
    assert mapper.map_identity_documents(xml_element("")) == []


def test_map_identity_document_features_empty(mapper):
    document = xml_element("<identityDocument id='ID1'/>")

    assert mapper.map_identity_document_features(document) == []


def test_map_date_period_missing(mapper):
    assert mapper.map_date_period(xml_element(""), "issueDate") is None


def test_map_date_period_complete(mapper):
    entity = xml_element("""
        <issueDate id="D1">
            <fromDateBegin>2020-01-01</fromDateBegin>
            <fromDateEnd>2020-01-02</fromDateEnd>
            <toDateBegin>2030-01-01</toDateBegin>
            <toDateEnd>2030-01-02</toDateEnd>
            <isApproximate>true</isApproximate>
            <isDateRange>true</isDateRange>
        </issueDate>
    """)

    assert mapper.map_date_period(entity, "issueDate") == {
        "id": "D1",
        "from_date_begin": "2020-01-01",
        "from_date_end": "2020-01-02",
        "to_date_begin": "2030-01-01",
        "to_date_end": "2030-01-02",
        "is_approximate": "true",
        "is_date_range": "true",
    }


# ------------------------------------------------------------------
# Relationships
# ------------------------------------------------------------------

def test_map_relationships(mapper):
    entity = xml_element("""
        <relationships>
            <relationship id="R1">
                <type refId="RT1">Owned By</type>
                <relatedEntity entityId="123">Example Company</relatedEntity>
                <quality refId="Q1">High</quality>
                <dateRange id="D1">
                    <fromDateBegin>2020-01-01</fromDateBegin>
                </dateRange>
                <comments>Relationship comment</comments>
            </relationship>
        </relationships>
    """)

    assert mapper.map_relationships(entity) == [{
        "id": "R1",
        "type": "Owned By",
        "type_ref_id": "RT1",
        "related_entity_name": "Example Company",
        "related_entity_id": "123",
        "quality": "High",
        "quality_ref_id": "Q1",
        "date_range": {
            "id": "D1",
            "from_date_begin": "2020-01-01",
            "from_date_end": None,
            "to_date_begin": None,
            "to_date_end": None,
            "is_approximate": None,
            "is_date_range": None,
        },
        "comments": "Relationship comment",
    }]


def test_map_relationship_without_related_entity(mapper):
    entity = xml_element("""
        <relationships>
            <relationship id="R1"/>
        </relationships>
    """)

    result = mapper.map_relationships(entity)

    assert result[0]["related_entity_name"] is None
    assert result[0]["related_entity_id"] is None


def test_map_relationships_empty(mapper):
    assert mapper.map_relationships(xml_element("")) == []


# ------------------------------------------------------------------
# Complete entity mapping
# ------------------------------------------------------------------

def test_map_entity_complete(mapper):
    entity = xml_element("""
        <generalInfo>
            <identityId>12345</identityId>
            <entityType refId="1">Individual</entityType>
        </generalInfo>
        <sanctionsLists>
            <sanctionsList id="SL1" refId="10">SDN</sanctionsList>
        </sanctionsLists>
        <sanctionsPrograms>
            <sanctionsProgram id="SP1" refId="20">IRAN</sanctionsProgram>
        </sanctionsPrograms>
        <sanctionsTypes>
            <sanctionsType id="ST1" refId="30">Blocking</sanctionsType>
        </sanctionsTypes>
        <legalAuthorities>
            <legalAuthority id="LA1" refId="40">EO</legalAuthority>
        </legalAuthorities>
        <names>
            <name id="N1">
                <isPrimary>true</isPrimary>
            </name>
        </names>
        <addresses>
            <address id="A1">
                <country refId="C1">India</country>
            </address>
        </addresses>
        <features>
            <feature id="F1">
                <value>1990-01-01</value>
            </feature>
        </features>
        <identityDocuments>
            <identityDocument id="ID1">
                <documentNumber>ABC123</documentNumber>
            </identityDocument>
        </identityDocuments>
        <relationships>
            <relationship id="R1">
                <relatedEntity entityId="456">Other Entity</relatedEntity>
            </relationship>
        </relationships>
    """)

    result = mapper.map_entity(entity)

    assert result["entity_id"] is None
    assert result["general_info"]["identity_id"] == "12345"
    assert len(result["sanctions_lists"]) == 1
    assert len(result["sanctions_programs"]) == 1
    assert len(result["sanctions_types"]) == 1
    assert len(result["legal_authorities"]) == 1
    assert len(result["names"]) == 1
    assert len(result["addresses"]) == 1
    assert len(result["features"]) == 1
    assert len(result["identity_documents"]) == 1
    assert len(result["relationships"]) == 1


def test_map_entity_empty(mapper):
    result = mapper.map_entity(xml_element(""))

    assert result == {
        "entity_id": None,
        "general_info": None,
        "sanctions_lists": [],
        "sanctions_programs": [],
        "sanctions_types": [],
        "legal_authorities": [],
        "names": [],
        "addresses": [],
        "features": [],
        "identity_documents": [],
        "relationships": [],
    }
