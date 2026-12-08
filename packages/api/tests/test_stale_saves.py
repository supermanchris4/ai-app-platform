"""Tests for a save of a record that changed since it was read (specs/21-api.md#error-response).

A versioned save checks its version in the UPDATE itself, so a second save from the same copy
matches no row and SQLAlchemy raises StaleDataError. The platform answers it with 409 `CONFLICT`
wherever the application does not turn it into its own `ConflictError`, so it is never a 500.
"""

from collections.abc import Generator
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, Integer, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from ai_app_platform import config
from ai_app_platform.dependencies import DbSession
from ai_app_platform.errors import error_body, general_exception_handler, install_error_handlers
from ai_app_platform.middleware import CorrelationMiddleware, UnexpectedErrorMiddleware


class Base(DeclarativeBase):
    pass


class Probe(Base):
    """A versioned record, as an application's would be (specs/99-generation-rules.md#concurrency)."""

    __tablename__ = "stale_save_probes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012  # SQLAlchemy's declarative form


@pytest.fixture
def probes(db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """A committed probe table, and the platform's own get_db opening real sessions on it."""
    Base.metadata.create_all(db_engine)
    with Session(db_engine) as session:
        session.add(Probe(id=1, name="first"))
        session.commit()
    monkeypatch.setattr(
        config, "_configuration", replace(config.configuration(), session_factory=sessionmaker(bind=db_engine))
    )
    yield
    Base.metadata.drop_all(db_engine)


def application(db_engine: Engine) -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(UnexpectedErrorMiddleware, handler=general_exception_handler)
    app.add_middleware(CorrelationMiddleware)

    @app.put("/probes/{probe_id}")
    def rename(probe_id: int, db: DbSession) -> None:
        probe = db.get_one(Probe, probe_id)
        # Another request saves the same record after this one read it.
        with db_engine.begin() as other:
            other.execute(
                text("UPDATE stale_save_probes SET name = 'other', version = version + 1 WHERE id = :id"),
                {"id": probe_id},
            )
        probe.name = "mine"  # saved when get_db commits

    @app.put("/probes/{probe_id}/fresh")
    def rename_fresh(probe_id: int, db: DbSession) -> None:
        db.get_one(Probe, probe_id).name = "mine"

    return app


@pytest.fixture
def client(db_engine: Engine, probes: None) -> TestClient:
    return TestClient(application(db_engine), raise_server_exceptions=False)


def test_a_save_from_a_stale_copy_answers_409_conflict(client: TestClient, db_engine: Engine) -> None:
    response = client.put("/probes/1")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["message"] == "The record has changed since it was loaded. Reload it and try again."
    assert error["correlation_id"]
    with db_engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM stale_save_probes WHERE id = 1")).scalar_one() == "other"


def test_a_save_from_a_current_copy_is_kept(client: TestClient, db_engine: Engine) -> None:
    assert client.put("/probes/1/fresh").status_code == 200
    with db_engine.connect() as connection:
        assert connection.execute(text("SELECT name, version FROM stale_save_probes WHERE id = 1")).one() == ("mine", 2)


def test_an_application_handler_for_the_same_error_is_used_instead(db_engine: Engine, probes: None) -> None:
    app = application(db_engine)

    async def own_handler(request: object, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=409, content=error_body(request, "CONFLICT", "Is out of date"))  # type: ignore[arg-type]

    app.add_exception_handler(StaleDataError, own_handler)

    response = TestClient(app, raise_server_exceptions=False).put("/probes/1")

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Is out of date"
