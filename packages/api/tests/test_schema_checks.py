"""The schema checks applications run over their models and migrated schema (schema_checks.py)."""

import uuid

from sqlalchemy import Column, Integer, MetaData, Table, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Session

from ai_app_platform.database import Base
from ai_app_platform.schema_checks import foreign_keys_without_index, keys_without_insert_sentinel


def key(**kwargs: object) -> Column[uuid.UUID]:
    return Column("id", PG_UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"), **kwargs)  # pyright: ignore[reportArgumentType]


def test_the_platforms_own_keys_are_generated_in_python_as_the_insert_sentinel() -> None:
    assert keys_without_insert_sentinel(Base.metadata) == []


def test_a_key_not_generated_in_python_or_not_the_sentinel_is_listed() -> None:
    metadata = MetaData()
    Table("good", metadata, key(default=uuid.uuid4, insert_sentinel=True))
    Table("database_only", metadata, key(insert_sentinel=True))
    Table("not_sentinel", metadata, key(default=uuid.uuid4))
    Table(
        "two_columns",
        metadata,
        Column("a", Integer, primary_key=True, default=1, insert_sentinel=True),
        Column("b", Integer, primary_key=True),
    )

    assert sorted(keys_without_insert_sentinel(metadata)) == ["database_only", "not_sentinel", "two_columns"]


def test_a_foreign_key_without_an_index_is_listed_until_one_leads_with_it(db_session: Session) -> None:
    connection = db_session.connection()
    connection.execute(text("CREATE TABLE check_parents (id integer PRIMARY KEY)"))
    connection.execute(
        text(
            "CREATE TABLE check_children (id integer PRIMARY KEY, other integer, "
            "parent_id integer REFERENCES check_parents (id))"
        )
    )
    assert foreign_keys_without_index(connection) == [("check_children", "parent_id")]

    connection.execute(text("CREATE INDEX ix_check_children_other_parent ON check_children (other, parent_id)"))
    assert foreign_keys_without_index(connection) == [("check_children", "parent_id")]

    connection.execute(text("CREATE INDEX ix_check_children_parent_id ON check_children (parent_id)"))
    assert foreign_keys_without_index(connection) == []


def test_another_schemas_foreign_keys_are_not_listed(db_session: Session) -> None:
    connection = db_session.connection()
    connection.execute(text("CREATE SCHEMA check_elsewhere"))
    connection.execute(text("CREATE TABLE check_elsewhere.parents (id integer PRIMARY KEY)"))
    connection.execute(
        text(
            "CREATE TABLE check_elsewhere.children "
            "(id integer PRIMARY KEY, parent_id integer REFERENCES check_elsewhere.parents (id))"
        )
    )

    assert foreign_keys_without_index(connection) == []
    assert foreign_keys_without_index(connection, schema="check_elsewhere") == [
        ("check_elsewhere.children", "parent_id")
    ]
