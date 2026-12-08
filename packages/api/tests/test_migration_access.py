"""The access `grant_runtime` gives the runtime user on an application's table (specs/30-data-model.md).
Needs the test database."""

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Connection, Engine, text

from ai_app_platform.migrations import RuntimeAccess, grant_runtime


def privileges(connection: Connection, table: str) -> set[str]:
    runtime = connection.execute(text("SELECT replace(current_user, '_migrator', '_runtime')")).scalar_one()
    return {
        privilege
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE")
        if connection.execute(
            text("SELECT has_table_privilege(:role, :table, :privilege)"),
            {"role": runtime, "table": table, "privilege": privilege},
        ).scalar_one()
    }


def test_a_later_grant_replaces_the_earlier_one(db_engine: Engine) -> None:
    with db_engine.connect() as connection, connection.begin() as transaction:
        connection.execute(text("CREATE TABLE rule_versions (id integer PRIMARY KEY)"))
        with Operations.context(MigrationContext.configure(connection)):
            grant_runtime("rule_versions")
            assert privileges(connection, "rule_versions") == {"SELECT", "INSERT", "UPDATE", "DELETE"}

            grant_runtime("rule_versions", access=RuntimeAccess.READ_ONLY)
            assert privileges(connection, "rule_versions") == {"SELECT"}

            grant_runtime("rule_versions", access=RuntimeAccess.APPEND_ONLY)
            assert privileges(connection, "rule_versions") == {"SELECT", "INSERT"}
        transaction.rollback()
