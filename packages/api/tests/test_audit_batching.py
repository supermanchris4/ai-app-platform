"""Audit records added together are inserted in batches, not one statement each (specs/31-audit.md).
Needs the test database."""

import uuid
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from ai_app_platform.audit.service import AuditService


def test_audit_records_added_together_are_inserted_in_batches(db_session: Session) -> None:
    statements: list[str] = []

    def count(*args: Any) -> None:
        statement = args[2]
        if statement.startswith("INSERT INTO audit_records"):
            statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", count)
    try:
        service = AuditService()
        records = [
            service.record(
                db_session,
                entity_type="record",
                entity_id=uuid.uuid4(),
                action="deleted",
                actor_id="someone",
                actor_type="internal",
            )
            for _ in range(1000)
        ]
        db_session.flush()
    finally:
        event.remove(engine, "before_cursor_execute", count)

    assert len({record.id for record in records}) == 1000
    # The ID is generated in Python and is the insert sentinel, so SQLAlchemy sends up to 1,000 rows a statement.
    assert len(statements) == 1
