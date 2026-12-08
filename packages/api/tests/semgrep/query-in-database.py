"""Cases for the filter-in-the-database Semgrep rule (src/ai_app_platform/semgrep/query-in-database.yml).

Not a pytest module. The platform's pull request checks run it with
`semgrep --test --config src/ai_app_platform/semgrep/query-in-database.yml tests/semgrep/query-in-database.py`.
"""

from typing import Any

db: Any = None
q: Any = None


def flagged() -> None:
    # ruleid: filter-in-the-database
    active = [row for row in db.scalars(q) if row.is_active]

    # ruleid: filter-in-the-database
    count = len(db.scalars(q).all())

    # ruleid: filter-in-the-database
    first = db.scalars(q).all()[0]

    rows = list(db.scalars(q))
    # ruleid: filter-in-the-database
    current = [r for r in rows if r.is_active]

    results = db.execute(q).all()
    # ruleid: filter-in-the-database
    total = len(results)

    print(active, count, first, current, total)


def allowed() -> None:
    # ok: filter-in-the-database
    active = list(db.scalars(q.where(True)))

    # ok: filter-in-the-database
    by_code = {row.code: row for row in db.scalars(q)}

    print(active, by_code)
