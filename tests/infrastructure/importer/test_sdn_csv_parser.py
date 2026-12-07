
import pytest

from app.infrastructure.importer.sdn_csv_parser import SdnCSVParser


def create_parser(file_path):
    parser = SdnCSVParser.__new__(SdnCSVParser)
    parser.file_path = file_path
    return parser


def test_parse_csv_returns_dictionary_rows(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "Name,Type,Country\n"
        "John Doe,Individual,USA\n"
        "ABC Corp,Entity,UK\n",
        encoding="utf-8",
    )

    parser = create_parser(csv_file)

    results = list(parser.parse())

    assert len(results) == 2
    assert results[0] == {
        "Name": "John Doe",
        "Type": "Individual",
        "Country": "USA",
    }
    assert results[1] == {
        "Name": "ABC Corp",
        "Type": "Entity",
        "Country": "UK",
    }


def test_parse_csv_handles_multiple_rows(tmp_path):
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "Name,Country\n"
        "John,USA\n"
        "Jane,UK\n"
        "Alex,Canada\n",
        encoding="utf-8",
    )

    parser = create_parser(csv_file)

    results = list(parser.parse())

    assert len(results) == 3


def test_parse_csv_empty_file(tmp_path):
    csv_file = tmp_path / "empty.csv"
    csv_file.write_text("", encoding="utf-8")

    parser = create_parser(csv_file)

    results = list(parser.parse())

    assert results == []


def test_parse_csv_handles_utf8_bom(tmp_path):
    csv_file = tmp_path / "bom.csv"
    csv_file.write_text(
        "\ufeffName,Country\n"
        "John,USA\n",
        encoding="utf-8",
    )

    parser = create_parser(csv_file)

    results = list(parser.parse())

    assert results[0] == {
        "Name": "John",
        "Country": "USA",
    }


def test_parse_csv_handles_quoted_fields_and_commas(tmp_path):
    csv_file = tmp_path / "quoted.csv"
    csv_file.write_text(
        'Name,Address\n'
        '"John Doe","Mumbai, Maharashtra"\n',
        encoding="utf-8",
    )

    parser = create_parser(csv_file)

    results = list(parser.parse())

    assert results[0]["Name"] == "John Doe"
    assert results[0]["Address"] == "Mumbai, Maharashtra"


def test_parse_csv_file_not_found(tmp_path):
    csv_file = tmp_path / "missing.csv"

    parser = create_parser(csv_file)

    with pytest.raises(FileNotFoundError):
        list(parser.parse())
