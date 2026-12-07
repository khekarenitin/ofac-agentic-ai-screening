
from unittest.mock import MagicMock, call, patch

import pytest

from app.infrastructure.repository.entity_repository import EntityRepository


@pytest.fixture
def repository():
    with patch(
        "app.infrastructure.repository.entity_repository.BaseRepository.__init__",
        return_value=None,
    ):
        return EntityRepository()


def test_entity_repository_initialization(repository):
    child_repositories = [
        "entity_name_repository",
        "name_translation_repository",
        "name_part_repository",
        "entity_address_repository",
        "address_translation_repository",
        "address_part_repository",
        "entity_feature_repository",
        "identity_document_repository",
        "identity_document_feature_repository",
        "entity_program_repository",
        "entity_sanctions_list_repository",
        "entity_sanctions_type_repository",
        "entity_legal_authority_repository",
        "entity_relationship_repository",
    ]

    for attribute in child_repositories:
        assert getattr(repository, attribute) is not None

    assert repository.pending_relationships == []


def test_entity_repository_table_name():
    assert EntityRepository.table_name == "ofac_entity"


@pytest.mark.parametrize(
    "value, expected",
    [
        (True, True),
        (False, False),
        (None, None),
        ("true", True),
        ("TRUE", True),
        ("1", True),
        ("yes", True),
        (" false ", False),
        ("FALSE", False),
        ("0", False),
        ("no", False),
        ("unknown", None),
        ("", None),
        (1, True),
        (0, False),
    ],
)
def test_to_bool(value, expected):
    assert EntityRepository._to_bool(value) is expected


def test_date_columns_with_empty_input():
    result = EntityRepository._date_columns(None)

    assert result == {
        "date_id": None,
        "from_date_begin": None,
        "from_date_end": None,
        "to_date_begin": None,
        "to_date_end": None,
        "is_approximate": None,
        "is_date_range": None,
    }


def test_date_columns_with_values():
    date_data = {
        "id": 101,
        "from_date_begin": "2020-01-01",
        "from_date_end": "2020-01-02",
        "to_date_begin": "2021-01-01",
        "to_date_end": "2021-01-02",
        "is_approximate": "true",
        "is_date_range": "false",
    }

    result = EntityRepository._date_columns(date_data)

    assert result == {
        "date_id": 101,
        "from_date_begin": "2020-01-01",
        "from_date_end": "2020-01-02",
        "to_date_begin": "2021-01-01",
        "to_date_end": "2021-01-02",
        "is_approximate": True,
        "is_date_range": False,
    }


def test_get_by_dataset_id(repository):
    repository.fetch_all = MagicMock(return_value=[(101, 1)])

    result = repository.get_by_dataset_id(16)

    assert result == [(101, 1)]

    query, params = repository.fetch_all.call_args.args

    assert "FROM ofac.ofac_entity" in query
    assert "WHERE dataset_id = %s" in query
    assert params == (16,)


def test_insert_batch_empty_records(repository):
    repository.db_manager = MagicMock()

    result = repository.insert_batch([])

    assert result == 0
    repository.db_manager.get_connection.assert_not_called()

def test_insert_batch_success(repository):
    repository.db_manager = MagicMock()

    connection = MagicMock()
    repository.db_manager.get_connection.return_value.__enter__.return_value = (
        connection
    )

    child_repository_names = [
        "entity_name_repository",
        "name_translation_repository",
        "name_part_repository",
        "entity_address_repository",
        "address_translation_repository",
        "address_part_repository",
        "entity_feature_repository",
        "identity_document_repository",
        "identity_document_feature_repository",
        "entity_program_repository",
        "entity_sanctions_list_repository",
        "entity_sanctions_type_repository",
        "entity_legal_authority_repository",
    ]

    for name in child_repository_names:
        setattr(repository, name, MagicMock())

    repository.create_batch = MagicMock(return_value=1)

    record = {
        "entity_id": 1001,
        "dataset_id": 16,
        "general_info": {
            "identity_id": 5001,
            "entity_type_ref_id": 1,
            "living_status_ref_id": 2,
            "remarks": "Test entity",
            "title": "Mr",
            "is_us_citizen": "false",
            "is_us_person": "true",
        },
    }

    result = repository.insert_batch([record])

    assert result == 1
    repository.create_batch.assert_called_once()

    entity_rows = repository.create_batch.call_args.args[0]

    assert entity_rows == [
        {
            "dataset_id": 16,
            "entity_id": 1001,
            "identity_id": 5001,
            "entity_type_ref_id": 1,
            "living_status_ref_id": 2,
            "remarks": "Test entity",
            "title": "Mr",
            "is_us_citizen": False,
            "is_us_person": True,
        }
    ]

    for name in child_repository_names:
        getattr(repository, name).create_batch.assert_called_once()


def test_insert_batch_failure(repository):
    repository.db_manager = MagicMock()
    repository.db_manager.get_connection.side_effect = Exception(
        "Database error"
    )

    record = {
        "entity_id": 1001,
        "dataset_id": 16,
    }

    with pytest.raises(Exception, match="Database error"):
        repository.insert_batch([record])


def test_map_names(repository):
    rows = {
        "names": [],
        "name_translations": [],
        "name_parts": [],
    }

    record = {
        "names": [
            {
                "id": 10,
                "is_primary": "true",
                "alias_type_ref_id": 5,
                "is_low_quality": "false",
                "translations": [
                    {
                        "id": 20,
                        "is_primary": "true",
                        "script_ref_id": 3,
                        "formatted_first_name": "John",
                        "formatted_last_name": "Doe",
                        "formatted_full_name": "John Doe",
                        "name_parts": [
                            {
                                "id": 30,
                                "part_type_ref_id": 1,
                                "value": "John",
                            }
                        ],
                    }
                ],
            }
        ]
    }

    repository._map_names(record, 100, 16, rows)

    assert rows["names"] == [
        {
            "dataset_id": 16,
            "name_id": 10,
            "entity_id": 100,
            "is_primary": True,
            "alias_type_ref_id": 5,
            "is_low_quality": False,
        }
    ]

    assert rows["name_translations"] == [
        {
            "dataset_id": 16,
            "translation_id": 20,
            "name_id": 10,
            "is_primary": True,
            "script_ref_id": 3,
            "formatted_first_name": "John",
            "formatted_last_name": "Doe",
            "formatted_full_name": "John Doe",
        }
    ]

    assert rows["name_parts"] == [
        {
            "dataset_id": 16,
            "name_part_id": 30,
            "name_id": 10,
            "translation_id": 20,
            "part_type_ref_id": 1,
            "part_value": "John",
        }
    ]


def test_map_addresses(repository):
    rows = {
        "addresses": [],
        "address_translations": [],
        "address_parts": [],
    }

    record = {
        "addresses": [
            {
                "id": 10,
                "country_ref_id": 5,
                "translations": [
                    {
                        "id": 20,
                        "is_primary": "true",
                        "script_ref_id": 3,
                        "country_ref_id": 5,
                        "address_parts": [
                            {
                                "id": 30,
                                "part_type_ref_id": 1,
                                "value": "Mumbai",
                            }
                        ],
                    }
                ],
            }
        ]
    }

    repository._map_addresses(record, 100, 16, rows)

    assert rows["addresses"] == [
        {
            "dataset_id": 16,
            "address_id": 10,
            "entity_id": 100,
            "country_ref_id": 5,
        }
    ]

    assert rows["address_translations"] == [
        {
            "dataset_id": 16,
            "address_translation_id": 20,
            "address_id": 10,
            "is_primary": True,
            "script_ref_id": 3,
            "country_ref_id": 5,
        }
    ]

    assert rows["address_parts"] == [
        {
            "dataset_id": 16,
            "address_part_id": 30,
            "address_id": 10,
            "address_translation_id": 20,
            "part_type_ref_id": 1,
            "part_value": "Mumbai",
        }
    ]


def test_map_features(repository):
    rows = {"features": []}

    record = {
        "features": [
            {
                "id": 10,
                "feature_type_id": 2,
                "version_id": 3,
                "value": "1990-01-01",
                "value_ref_id": 4,
                "value_date": {
                    "id": 50,
                    "from_date_begin": "1990-01-01",
                    "from_date_end": None,
                    "to_date_begin": None,
                    "to_date_end": None,
                    "is_approximate": "false",
                    "is_date_range": "false",
                },
                "is_primary": "true",
                "reliability_ref_id": 5,
                "comments": "DOB",
            }
        ]
    }

    repository._map_features(record, 100, 16, rows)

    assert rows["features"] == [
        {
            "dataset_id": 16,
            "feature_id": 10,
            "entity_id": 100,
            "feature_type_id": 2,
            "version_id": 3,
            "feature_value": "1990-01-01",
            "value_ref_id": 4,
            "value_date_id": 50,
            "value_from_date_begin": "1990-01-01",
            "value_from_date_end": None,
            "value_to_date_begin": None,
            "value_to_date_end": None,
            "value_is_approximate": False,
            "value_is_date_range": False,
            "is_primary": True,
            "reliability_ref_id": 5,
            "comments": "DOB",
        }
    ]


def test_map_identity_documents(repository):
    rows = {
        "identity_documents": [],
        "identity_document_features": [],
    }

    record = {
        "identity_documents": [
            {
                "id": 10,
                "type_ref_id": 2,
                "name_id": 20,
                "name_translation_id": 21,
                "name": "Passport",
                "document_number": "P12345",
                "is_valid": "true",
                "issuing_country_ref_id": 5,
                "issue_date": {
                    "id": 30,
                    "from_date_begin": "2020-01-01",
                },
                "expiration_date": {
                    "id": 31,
                    "to_date_begin": "2030-01-01",
                },
                "comments": "Test document",
                "features": [
                    {
                        "id": 40,
                        "feature_version_id": 41,
                        "value": "Passport number",
                    }
                ],
            }
        ]
    }

    repository._map_identity_documents(record, 100, 16, rows)

    document = rows["identity_documents"][0]

    assert document["identity_document_id"] == 10
    assert document["entity_id"] == 100
    assert document["document_type_ref_id"] == 2
    assert document["document_name"] == "Passport"
    assert document["document_number"] == "P12345"
    assert document["is_valid"] is True
    assert document["issuing_country_ref_id"] == 5
    assert document["issue_date_id"] == 30
    assert document["issue_from_date_begin"] == "2020-01-01"
    assert document["expiration_date_id"] == 31
    assert document["expiration_to_date_begin"] == "2030-01-01"

    assert rows["identity_document_features"] == [
        {
            "dataset_id": 16,
            "id_feature_id": 40,
            "identity_document_id": 10,
            "feature_version_id": 41,
            "feature_value": "Passport number",
        }
    ]


def test_map_sanctions(repository):
    rows = {
        "programs": [],
        "sanctions_lists": [],
        "sanctions_types": [],
        "legal_authorities": [],
    }

    record = {
        "sanctions_programs": [
            {"id": 10, "ref_id": 100}
        ],
        "sanctions_lists": [
            {
                "id": 20,
                "ref_id": 200,
                "date_published": "2024-01-01",
            }
        ],
        "sanctions_types": [
            {"id": 30, "ref_id": 300}
        ],
        "legal_authorities": [
            {"id": 40, "ref_id": 400}
        ],
    }

    repository._map_sanctions(record, 100, 16, rows)

    assert rows["programs"] == [
        {
            "dataset_id": 16,
            "sanctions_program_id": 10,
            "entity_id": 100,
            "ref_id": 100,
        }
    ]

    assert rows["sanctions_lists"] == [
        {
            "dataset_id": 16,
            "sanctions_list_id": 20,
            "entity_id": 100,
            "ref_id": 200,
            "date_published": "2024-01-01",
        }
    ]

    assert rows["sanctions_types"] == [
        {
            "dataset_id": 16,
            "sanctions_type_id": 30,
            "entity_id": 100,
            "ref_id": 300,
        }
    ]

    assert rows["legal_authorities"] == [
        {
            "dataset_id": 16,
            "legal_authority_id": 40,
            "entity_id": 100,
            "ref_id": 400,
        }
    ]


def test_insert_batch_collects_pending_relationships(repository):
    repository.db_manager = MagicMock()

    connection = MagicMock()
    repository.db_manager.get_connection.return_value.__enter__.return_value = (
        connection
    )

    child_repository_names = [
        "entity_name_repository",
        "name_translation_repository",
        "name_part_repository",
        "entity_address_repository",
        "address_translation_repository",
        "address_part_repository",
        "entity_feature_repository",
        "identity_document_repository",
        "identity_document_feature_repository",
        "entity_program_repository",
        "entity_sanctions_list_repository",
        "entity_sanctions_type_repository",
        "entity_legal_authority_repository",
    ]

    for name in child_repository_names:
        setattr(repository, name, MagicMock())

    repository.create_batch = MagicMock(return_value=1)

    record = {
        "entity_id": 1001,
        "dataset_id": 16,
        "relationships": [
            {
                "id": 501,
                "type_ref_id": 2,
                "related_entity_id": 1002,
                "related_entity_name": "Related Entity",
                "quality_ref_id": 3,
                "comments": "Related party",
                "date_range": {
                    "id": 10,
                    "from_date_begin": "2020-01-01",
                    "is_approximate": "false",
                    "is_date_range": "true",
                },
            }
        ],
    }

    result = repository.insert_batch([record])

    assert result == 1
    assert len(repository.pending_relationships) == 1

    assert repository.pending_relationships[0] == {
        "dataset_id": 16,
        "relationship_id": 501,
        "entity_id": 1001,
        "relationship_type_ref_id": 2,
        "related_entity_id": 1002,
        "related_entity_name": "Related Entity",
        "quality_ref_id": 3,
        "comments": "Related party",
        "date_range_id": 10,
        "date_from_date_begin": "2020-01-01",
        "date_from_date_end": None,
        "date_to_date_begin": None,
        "date_to_date_end": None,
        "date_is_approximate": False,
        "date_is_date_range": True,
    }


def test_flush_relationships_empty(repository):
    assert repository.flush_relationships() == 0


def test_flush_relationships_inserts_valid_relationships(repository):
    repository.db_manager = MagicMock()

    connection = MagicMock()
    repository.db_manager.get_connection.return_value.__enter__.return_value = (
        connection
    )

    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [(1001,), (1002,)]

    relationship = {
        "dataset_id": 16,
        "relationship_id": 501,
        "entity_id": 1001,
        "related_entity_id": 1002,
    }

    repository.pending_relationships = [relationship]
    repository.entity_relationship_repository = MagicMock()
    repository.entity_relationship_repository.create_batch.return_value = 1

    result = repository.flush_relationships()

    assert result == 1

    repository.entity_relationship_repository.create_batch.assert_called_once_with(
        [relationship], connection
    )

    assert repository.pending_relationships == []


def test_flush_relationships_skips_unresolved_entities(repository):
    repository.db_manager = MagicMock()

    connection = MagicMock()
    repository.db_manager.get_connection.return_value.__enter__.return_value = (
        connection
    )

    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [(1001,)]

    valid_relationship = {
        "dataset_id": 16,
        "relationship_id": 501,
        "entity_id": 1001,
        "related_entity_id": 1001,
    }

    invalid_relationship = {
        "dataset_id": 16,
        "relationship_id": 502,
        "entity_id": 1001,
        "related_entity_id": 9999,
    }

    repository.pending_relationships = [
        valid_relationship,
        invalid_relationship,
    ]

    repository.entity_relationship_repository = MagicMock()
    repository.entity_relationship_repository.create_batch.return_value = 1

    result = repository.flush_relationships()

    assert result == 1

    repository.entity_relationship_repository.create_batch.assert_called_once_with(
        [valid_relationship], connection
    )

    assert repository.pending_relationships == []


def test_flush_relationships_clears_pending_relationships(repository):
    repository.db_manager = MagicMock()

    connection = MagicMock()
    repository.db_manager.get_connection.return_value.__enter__.return_value = (
        connection
    )

    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [(1001,), (1002,)]

    repository.pending_relationships = [
        {
            "dataset_id": 16,
            "relationship_id": 501,
            "entity_id": 1001,
            "related_entity_id": 1002,
        }
    ]

    repository.entity_relationship_repository = MagicMock()
    repository.entity_relationship_repository.create_batch.return_value = 1

    repository.flush_relationships()

    assert repository.pending_relationships == []


def test_flush_relationships_failure(repository):
    repository.db_manager = MagicMock()
    repository.db_manager.get_connection.side_effect = Exception(
        "Database error"
    )

    repository.pending_relationships = [
        {
            "dataset_id": 16,
            "relationship_id": 501,
            "entity_id": 1001,
            "related_entity_id": 1002,
        }
    ]

    with pytest.raises(Exception, match="Database error"):
        repository.flush_relationships()

    # Pending relationships should remain available after a failure.
    assert len(repository.pending_relationships) == 1
