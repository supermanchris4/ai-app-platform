"""Checks an application's tests run over its schema, for two of the template's data model conventions.

The template's 30-data-model.md requires every table's key to be generated in Python as well as by the
database and marked as the insert sentinel, so rows added together are inserted in batches, and every
foreign key column to lead an index. A model or migration that misses one still works, so only a check
finds it. An application's tests assert that each check returns an empty list:

    assert keys_without_insert_sentinel(Base.metadata) == []
    assert foreign_keys_without_index(db_session.connection()) == []
"""

from sqlalchemy import Connection, MetaData, text


def keys_without_insert_sentinel(metadata: MetaData) -> list[str]:
    """The tables whose key is not generated in Python or is not the insert sentinel, by name.

    A table with a key of more than one column is listed too: the convention is one generated key.
    """
    missing: list[str] = []
    for table in metadata.sorted_tables:
        columns = list(table.primary_key.columns)
        if len(columns) != 1 or columns[0].default is None or not columns[0]._insert_sentinel:  # pyright: ignore[reportPrivateUsage]
            missing.append(table.name)
    return missing


def foreign_keys_without_index(connection: Connection, schema: str = "public") -> list[tuple[str, str]]:
    """Each foreign key in the database whose first column leads no index, as (table, column), in order.

    Reads the migrated schema, so an index left out of a migration is found as well as one left out of
    a model. Every column of a foreign key of several columns should be covered by the index; the check
    looks at the first, which an index serving the key leads.
    """
    rows = connection.execute(
        text(
            """
            SELECT c.conrelid::regclass::text AS table_name, a.attname AS column_name
            FROM pg_constraint c
            JOIN pg_namespace n ON n.oid = c.connamespace
            JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
            WHERE c.contype = 'f'
              AND n.nspname = :schema
              AND NOT EXISTS (
                  SELECT 1 FROM pg_index i WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]
              )
            ORDER BY 1, 2
            """
        ),
        {"schema": schema},
    )
    return [(row.table_name, row.column_name) for row in rows]
