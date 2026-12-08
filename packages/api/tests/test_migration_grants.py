"""Unit tests for the runtime grants made by migrations."""

import pytest

from ai_app_platform.migrations import RuntimeAccess, runtime_grant_sql, runtime_role


def test_runtime_role_is_named_from_the_migration_user() -> None:
    assert runtime_role("example_migrator") == "example_runtime"
    assert runtime_role("other_migrator") == "other_runtime"


def test_migrations_refuse_any_other_user() -> None:
    with pytest.raises(RuntimeError, match="migrator user"):
        runtime_role("example")


def test_audit_records_are_insert_and_read_only() -> None:
    assert (
        runtime_grant_sql("audit_records", "example_runtime")
        == 'GRANT SELECT, INSERT ON TABLE "audit_records" TO "example_runtime"'
    )


def test_other_tables_get_read_and_write() -> None:
    assert runtime_grant_sql("assertions", "example_runtime") == (
        'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "assertions" TO "example_runtime"'
    )


def test_a_table_can_be_read_only() -> None:
    assert runtime_grant_sql("rule_versions", "example_runtime", RuntimeAccess.READ_ONLY) == (
        'GRANT SELECT ON TABLE "rule_versions" TO "example_runtime"'
    )


def test_a_table_can_be_append_only() -> None:
    assert runtime_grant_sql("rule_versions", "example_runtime", RuntimeAccess.APPEND_ONLY) == (
        'GRANT SELECT, INSERT ON TABLE "rule_versions" TO "example_runtime"'
    )


@pytest.mark.parametrize("access", [RuntimeAccess.READ_WRITE, RuntimeAccess.READ_ONLY])
def test_audit_records_cannot_be_given_other_access(access: RuntimeAccess) -> None:
    with pytest.raises(ValueError, match="append-only"):
        runtime_grant_sql("audit_records", "example_runtime", access)
