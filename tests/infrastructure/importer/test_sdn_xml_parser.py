
from pathlib import Path

import pytest
from lxml import etree

from app.infrastructure.importer.sdn_xml_parser import SdnXmlParser


NAMESPACE = SdnXmlParser.NAMESPACE

NS = f"{{{NAMESPACE}}}"


@pytest.fixture
def xml_file(tmp_path):
    """Create an XML file for parser tests."""

    def _create(content):
        file_path = tmp_path / "ofac_test.xml"
        file_path.write_text(content, encoding="utf-8")
        return file_path

    return _create


@pytest.fixture
def parser_factory(tmp_path):
    def _create(content):
        xml_file = tmp_path / "test_ofac.xml"
        xml_file.write_text(content, encoding="utf-8")

        return SdnXmlParser(file_path=xml_file)

    return _create

# ---------------------------------------------------------
# A. Entity parsing
# ---------------------------------------------------------

def test_parse_single_entity(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100">
                <name>HIZBALLAH</name>
            </entity>
        </root>
    """)

    entities = list(parser.parse())

    assert len(entities) == 1
    assert entities[0].get("id") == "100"
    assert entities[0].find(f"{NS}name").text == "HIZBALLAH"


def test_parse_multiple_entities(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100"><name>HIZBALLAH</name></entity>
            <entity id="200"><name>ISIS-K</name></entity>
        </root>
    """)

    entities = list(parser.parse())

    assert len(entities) == 2
    assert [entity.get("id") for entity in entities] == [
        "100", "200"
    ]


def test_parse_ignores_non_entity_elements(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="1">
                <type>Country</type>
                <value>India</value>
            </referenceValue>
            <entity id="100">
                <name>HIZBALLAH</name>
            </entity>
            <featureType featureTypeId="10">
                <type>Nationality</type>
            </featureType>
        </root>
    """)

    entities = list(parser.parse())

    assert len(entities) == 1
    assert entities[0].get("id") == "100"


def test_parse_preserves_entity_attributes_and_children(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100" profile="test">
                <name>HIZBALLAH</name>
                <alias>HIZB ALLAH</alias>
            </entity>
        </root>
    """)

    entities = list(parser.parse())

    entity = entities[0]

    assert entity.get("id") == "100"
    assert entity.get("profile") == "test"
    assert entity.find(f"{NS}name").text == "HIZBALLAH"
    assert entity.find(f"{NS}alias").text == "HIZB ALLAH"


def test_parse_empty_xml(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
        </root>
    """)

    assert list(parser.parse()) == []


def test_parse_invalid_xml(parser_factory):
    parser = parser_factory("""
        <root>
            <entity id="100">
        </root>
    """)

    with pytest.raises(etree.XMLSyntaxError):
        list(parser.parse())


def test_parse_uses_expected_namespace(parser_factory):
    parser = parser_factory("""
        <root xmlns="https://example.com/wrong-namespace">
            <entity id="100">
                <name>HIZBALLAH</name>
            </entity>
        </root>
    """)

    assert list(parser.parse()) == []


# ---------------------------------------------------------
# B. Reference value parsing
# ---------------------------------------------------------

def test_parse_reference_value(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
                <code>IND</code>
                <isoCode>IN</isoCode>
                <advancedXmlOffset>100</advancedXmlOffset>
            </referenceValue>
        </root>
    """)

    records = list(parser.parse_reference_values())

    assert len(records) == 1
    assert records[0] == {
        "ref_id": "10",
        "reference_type": "Country",
        "reference_value": "India",
        "code": "IND",
        "iso_code": "IN",
        "advanced_xml_offset": "100",
    }


def test_parse_multiple_reference_values(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
            </referenceValue>
            <referenceValue refId="20">
                <type>Country</type>
                <value>Lebanon</value>
            </referenceValue>
        </root>
    """)

    records = list(parser.parse_reference_values())

    assert len(records) == 2
    assert [record["reference_value"] for record in records] == [
        "India", "Lebanon"
    ]


def test_parse_reference_value_with_missing_fields(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
            </referenceValue>
        </root>
    """)

    record = next(parser.parse_reference_values())

    assert record["ref_id"] == "10"
    assert record["reference_type"] == "Country"
    assert record["reference_value"] == "India"
    assert record["code"] is None
    assert record["iso_code"] is None
    assert record["advanced_xml_offset"] is None


def test_parse_reference_values_empty(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
        </root>
    """)

    assert list(parser.parse_reference_values()) == []


def test_parse_reference_value_preserves_advanced_xml_offset(
    parser_factory
):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
                <advancedXmlOffset>250</advancedXmlOffset>
            </referenceValue>
        </root>
    """)

    record = next(parser.parse_reference_values())

    assert record["advanced_xml_offset"] == "250"


# ---------------------------------------------------------
# C. Feature type parsing
# ---------------------------------------------------------

def test_parse_feature_type(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <featureType featureTypeId="10">
                <type>Nationality Country</type>
            </featureType>
        </root>
    """)

    records = list(parser.parse_feature_types())

    assert len(records) == 1
    assert records[0]["feature_type_id"] == "10"
    assert records[0]["feature_type"] == "Nationality Country"


def test_parse_feature_type_with_detail_type(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <featureType featureTypeId="10">
                <type>Nationality Country</type>
                <detailType refId="25"/>
            </featureType>
        </root>
    """)

    record = next(parser.parse_feature_types())

    assert record["detail_type_ref_id"] == "25"


def test_parse_feature_type_without_detail_type(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <featureType featureTypeId="10">
                <type>Nationality Country</type>
            </featureType>
        </root>
    """)

    record = next(parser.parse_feature_types())

    assert record["detail_type_ref_id"] is None


def test_parse_feature_type_publication_fields(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <featureType featureTypeId="10">
                <type>Nationality Country</type>
                <publishExclude>false</publishExclude>
                <publishDescription>Nationality information</publishDescription>
                <publishOrder>5</publishOrder>
            </featureType>
        </root>
    """)

    record = next(parser.parse_feature_types())

    assert record["publish_exclude"] == "false"
    assert record["publish_description"] == "Nationality information"
    assert record["publish_order"] == "5"


def test_parse_multiple_feature_types(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <featureType featureTypeId="10">
                <type>Nationality Country</type>
            </featureType>
            <featureType featureTypeId="20">
                <type>Birthdate</type>
            </featureType>
        </root>
    """)

    records = list(parser.parse_feature_types())

    assert len(records) == 2
    assert [record["feature_type"] for record in records] == [
        "Nationality Country", "Birthdate"
    ]


def test_parse_feature_types_empty(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
        </root>
    """)

    assert list(parser.parse_feature_types()) == []


# ---------------------------------------------------------
# D. Publication information
# ---------------------------------------------------------

def test_parse_publication_info(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <publicationInfo>
                <dataAsOf>2026-11-29T00:00:00</dataAsOf>
                <filters>All records</filters>
            </publicationInfo>
        </root>
    """)

    records = list(parser.parse_publication_info())

    assert len(records) == 1
    assert records[0] == {
        "data_as_of": "2026-11-29T00:00:00",
        "filters": "All records",
    }


def test_parse_publication_info_missing_fields(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <publicationInfo>
                <dataAsOf>2026-11-29T00:00:00</dataAsOf>
            </publicationInfo>
        </root>
    """)

    record = next(parser.parse_publication_info())

    assert record["data_as_of"] == "2026-11-29T00:00:00"
    assert record["filters"] is None


def test_parse_publication_info_empty(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
        </root>
    """)

    assert list(parser.parse_publication_info()) == []


# ---------------------------------------------------------
# E. Metadata aggregation
# ---------------------------------------------------------

def test_parse_metadata_complete(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <publicationInfo>
                <dataAsOf>2026-11-29T00:00:00</dataAsOf>
                <filters>All records</filters>
            </publicationInfo>

            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
            </referenceValue>

            <featureType featureTypeId="20">
                <type>Birthdate</type>
            </featureType>
        </root>
    """)

    metadata = parser.parse_metadata()

    assert metadata["publication_info"]["data_as_of"] == (
        "2026-11-29T00:00:00"
    )
    assert len(metadata["reference_values"]) == 1
    assert len(metadata["feature_types"]) == 1


def test_parse_metadata_without_publication_info(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
            </referenceValue>
        </root>
    """)

    metadata = parser.parse_metadata()

    assert metadata["publication_info"] is None


def test_parse_metadata_without_reference_values(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <publicationInfo>
                <dataAsOf>2026-11-29T00:00:00</dataAsOf>
            </publicationInfo>
            <featureType featureTypeId="20">
                <type>Birthdate</type>
            </featureType>
        </root>
    """)

    metadata = parser.parse_metadata()

    assert metadata["reference_values"] == []


def test_parse_metadata_without_feature_types(parser_factory):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <publicationInfo>
                <dataAsOf>2026-11-29T00:00:00</dataAsOf>
            </publicationInfo>
            <referenceValue refId="10">
                <type>Country</type>
                <value>India</value>
            </referenceValue>
        </root>
    """)

    metadata = parser.parse_metadata()

    assert metadata["feature_types"] == []


# ---------------------------------------------------------
# F. XML traversal
# ---------------------------------------------------------

def test_traverse_xml_single_element(parser_factory, capsys):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100">HIZBALLAH</entity>
        </root>
    """)

    entity = next(parser.parse())

    parser.traverse_xml(entity)

    output = capsys.readouterr().out

    assert "entity" in output
    assert "100" in output
    assert "HIZBALLAH" in output


def test_traverse_xml_nested_elements(parser_factory, capsys):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100">
                <name>HIZBALLAH</name>
                <alias>HIZB ALLAH</alias>
            </entity>
        </root>
    """)

    entity = next(parser.parse())

    parser.traverse_xml(entity)

    output = capsys.readouterr().out
    lines = output.splitlines()

    assert any("entity" in line for line in lines)
    assert any("name" in line for line in lines)
    assert any("alias" in line for line in lines)

    name_line = next(line for line in lines if "name" in line)
    entity_line = next(line for line in lines if "entity" in line)

    assert len(name_line) - len(name_line.lstrip()) > (
        len(entity_line) - len(entity_line.lstrip())
    )


def test_traverse_xml_empty_element(parser_factory, capsys):
    parser = parser_factory(f"""
        <root xmlns="{NAMESPACE}">
            <entity id="100"/>
        </root>
    """)

    entity = next(parser.parse())

    parser.traverse_xml(entity)

    output = capsys.readouterr().out

    assert "entity" in output
    assert "100" in output
    assert "Value: None" in output
