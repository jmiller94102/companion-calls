"""Milestone 01: db/schema.sql, db/contract.py and every database agree with CONTRACT.md."""
import pytest

from db import contract
from tests.contract import docspec as d


@pytest.fixture(scope="module")
def doc_db():
    with d.Scratch(d.doc_schema_sql(), "doc") as name:
        yield name


@pytest.fixture(scope="module")
def file_db():
    with d.Scratch((d.ROOT / "db/schema.sql").read_text(), "file") as name:
        yield name


def test_schema_file_equals_the_contract_doc(doc_db, file_db):
    assert len(d.columns(doc_db)) >= 29
    assert d.columns(file_db) == d.columns(doc_db)
    assert d.constraints(file_db) == d.constraints(doc_db)
    assert d.extras(file_db) == d.extras(doc_db)


def test_contract_py_lists_the_same_tables_columns_and_types(file_db):
    live = {t: {c: v[0] for c, v in cols.items()} for t, cols in d.columns(file_db).items()}
    assert contract.TABLES == live


def test_contract_py_enums_equal_the_checks(file_db):
    want = {key: {m.value for m in enum} for key, enum in contract.ENUM_COLUMNS.items()}
    assert d.text_checks(file_db) == want


def test_extensions_view_and_version(file_db):
    ext, views, version = d.extras(file_db)
    assert {"vector", "pgcrypto"} <= ext
    assert views == {"call_transcripts"}
    assert version == [contract.SCHEMA_VERSION] == [1]


@pytest.mark.parametrize("db", ["companion"] + d.FAKE_DBS)
def test_every_database_has_the_same_schema(db, file_db):
    assert d.columns(db) == d.columns(file_db)
    assert d.constraints(db) == d.constraints(file_db)
    assert d.extras(db) == d.extras(file_db)


def test_data_source_tables():
    with_column = {t for t, cols in contract.TABLES.items() if "data_source" in cols}
    assert set(contract.DATA_SOURCE_TABLES) == with_column
    assert with_column == {"communities", "residents", "calls", "events", "episodes", "facts",
                           "people", "stories", "clinician_flags", "alerts", "family_updates"}


def test_the_comparison_sees_type_sizes_and_view_bodies(file_db):
    assert d.columns(file_db)["episodes"]["embedding"][3] == "vector(768)"
    views = d.constraints(file_db)[2]
    assert [v[0] for v in views] == ["call_transcripts"] and "string_agg" in views[0][1]
