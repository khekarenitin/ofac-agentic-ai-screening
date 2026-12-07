
from app.domain.models import (
    OfacDataset,
    OfacReferenceValue,
    OfacFeatureType,
    OfacEntity,
    OfacEntitySanctionsList,
    OfacEntityProgram,
    OfacEntitySanctionsType,
    OfacEntityLegalAuthority,
    OfacEntityName,
    OfacNameTranslation,
    OfacNamePart,
    OfacEntityAddress,
    OfacAddressTranslation,
    OfacAddressPart,
    OfacEntityFeature,
    OfacIdentityDocument,
    OfacIdentityDocumentFeature,
    OfacEntityRelationship,
    OfacDatePeriod,
)


def test_dataset():
    dataset = OfacDataset(
        data_as_of="2026-11-23T00:00:00-05:00"
    )

    assert dataset.data_as_of == "2026-11-23T00:00:00-05:00"
    assert dataset.status == "LOADING"


def test_reference_value():
    reference = OfacReferenceValue(
        ref_id="11090",
        type="COUNTRY",
        value="France",
        iso_code="FR"
    )

    assert reference.ref_id == "11090"
    assert reference.value == "France"
    print("Reference value model: PASS")


def test_feature_type():
    feature_type = OfacFeatureType(
        feature_type_id="8",
        type="Birthdate",
        detail_type="DATE",
        detail_type_ref_id="1430",
        publish_exclude="false",
        publish_description="DOB",
        publish_order="1"
    )

    assert feature_type.feature_type_id == "8"
    assert feature_type.detail_type == "DATE"
    print("Feature type model: PASS")


def test_entity():
    entity = OfacEntity(
        entity_id="2686",
        identity_id="4432",
        entity_type="Individual",
        entity_type_ref_id="600"
    )

    assert entity.entity_id == "2686"
    assert entity.names == []
    assert entity.addresses == []
    assert entity.relationships == []
    print("Entity model: PASS")


def test_sanctions_list():
    model = OfacEntitySanctionsList(
        id="1",
        entity_id="2686",
        ref_id="100",
        value="SDN"
    )

    assert model.entity_id == "2686"
    print("Sanctions list model: PASS")


def test_entity_program():
    model = OfacEntityProgram(
        id="1",
        entity_id="2686",
        ref_id="200",
        value="Program A"
    )

    assert model.ref_id == "200"
    print("Entity program model: PASS")


def test_sanctions_type():
    model = OfacEntitySanctionsType(
        id="1",
        entity_id="2686",
        ref_id="300",
        value="Block"
    )

    assert model.value == "Block"
    print("Sanctions type model: PASS")


def test_legal_authority():
    model = OfacEntityLegalAuthority(
        id="1",
        entity_id="2686",
        ref_id="400",
        value="Legal authority"
    )

    assert model.entity_id == "2686"
    print("Legal authority model: PASS")


def test_name():
    model = OfacEntityName(
        id="19574",
        entity_id="2686",
        is_primary="true",
        alias_type="A.K.A."
    )

    assert model.id == "19574"
    assert model.translations == []
    print("Entity name model: PASS")


def test_name_translation():
    model = OfacNameTranslation(
        id="4375",
        name_id="19574",
        is_primary="true",
        script="Latin",
        formatted_full_name="Example Name"
    )

    assert model.name_id == "19574"
    assert model.name_parts == []
    print("Name translation model: PASS")


def test_name_part():
    model = OfacNamePart(
        id="6700",
        translation_id="4375",
        type="Entity Name",
        value="Example"
    )

    assert model.translation_id == "4375"
    print("Name part model: PASS")


def test_address():
    model = OfacEntityAddress(
        id="100",
        entity_id="2686",
        country="France",
        country_ref_id="11090"
    )

    assert model.country == "France"
    assert model.translations == []
    print("Entity address model: PASS")


def test_address_translation():
    model = OfacAddressTranslation(
        id="200",
        address_id="100",
        is_primary="true",
        country="France"
    )

    assert model.address_id == "100"
    assert model.address_parts == []
    print("Address translation model: PASS")


def test_address_part():
    model = OfacAddressPart(
        id="300",
        translation_id="200",
        type="City",
        value="Paris"
    )

    assert model.value == "Paris"
    print("Address part model: PASS")


def test_feature():
    model = OfacEntityFeature(
        id="36111",
        entity_id="2686",
        feature_type="Website",
        feature_type_id="14",
        version_id="33830",
        value="www.example.com"
    )

    assert model.feature_type == "Website"
    print("Entity feature model: PASS")


def test_date_period():
    model = OfacDatePeriod(
        id="500",
        from_date_begin="2020-01-01",
        is_approximate="false",
        is_date_range="false"
    )

    assert model.from_date_begin == "2020-01-01"
    print("Date period model: PASS")


def test_identity_document():
    issue_date = OfacDatePeriod(
        id="501",
        from_date_begin="2020-01-01"
    )

    model = OfacIdentityDocument(
        id="600",
        entity_id="2686",
        type="Passport",
        type_ref_id="700",
        document_number="P123456",
        issuing_country="France",
        issue_date=issue_date
    )

    assert model.issue_date.from_date_begin == "2020-01-01"
    assert model.features == []
    print("Identity document model: PASS")


def test_identity_document_feature():
    model = OfacIdentityDocumentFeature(
        id="800",
        identity_document_id="600",
        feature_version_id="900",
        value="Example"
    )

    assert model.identity_document_id == "600"
    print("Identity document feature model: PASS")


def test_relationship():
    date_range = OfacDatePeriod(
        id="1000",
        from_date_begin="2020-01-01"
    )

    model = OfacEntityRelationship(
        id="1100",
        entity_id="2686",
        type="Acting for or on behalf of",
        type_ref_id="15002",
        related_entity_name="HIZBALLAH",
        related_entity_id="4697",
        date_range=date_range
    )

    assert model.related_entity_id == "4697"
    assert model.date_range.from_date_begin == "2020-01-01"
    print("Entity relationship model: PASS")


def test_nested_entity():
    entity = OfacEntity(entity_id="2686")

    name = OfacEntityName(
        id="19574",
        entity_id="2686"
    )

    translation = OfacNameTranslation(
        id="4375",
        name_id="19574"
    )

    translation.name_parts.append(
        OfacNamePart(
            id="6700",
            translation_id="4375",
            type="Entity Name",
            value="Example"
        )
    )

    name.translations.append(translation)
    entity.names.append(name)

    assert entity.names[0].translations[0].name_parts[0].value == "Example"

    print("Nested entity relationships: PASS")


def main():
    print("\n========== OFAC MODEL TESTS ==========\n")

    test_dataset()
    test_reference_value()
    test_feature_type()
    test_entity()
    test_sanctions_list()
    test_entity_program()
    test_sanctions_type()
    test_legal_authority()
    test_name()
    test_name_translation()
    test_name_part()
    test_address()
    test_address_translation()
    test_address_part()
    test_feature()
    test_date_period()
    test_identity_document()
    test_identity_document_feature()
    test_relationship()
    test_nested_entity()

    print("\n========== ALL MODEL TESTS PASSED ==========\n")


if __name__ == "__main__":
    main()
