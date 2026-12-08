"""Unit tests for provider discovery and signing key refresh."""

from typing import Any

import httpx
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from ai_app_platform.auth.context import AccessDeniedError, ActorType, AuthContext
from ai_app_platform.auth.permissions import require_permission
from ai_app_platform.auth.providers import KEY_REFRESH_INTERVAL_SECONDS, Provider, UnknownSigningKeyError, discover
from ai_app_platform.errors import install_error_handlers
from ai_app_platform.testing import TestIssuer


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_discovery_reads_the_document_and_keys() -> None:
    issuer = TestIssuer()
    document = {
        "issuer": issuer.metadata.issuer,
        "authorization_endpoint": issuer.metadata.authorization_endpoint,
        "token_endpoint": issuer.metadata.token_endpoint,
        "jwks_uri": issuer.metadata.jwks_uri,
    }

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(200, json=document)
        return httpx.Response(200, json=issuer.jwks())

    provider = discover(
        "internal",
        "https://issuer.test/.well-known/openid-configuration",
        "app",
        httpx.Client(transport=httpx.MockTransport(respond)),
    )
    assert provider.metadata.issuer == issuer.metadata.issuer
    assert provider.metadata.end_session_endpoint is None
    assert provider.signing_key(issuer.kid).key_id == issuer.kid


def test_discovery_failure_stops_start_up() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503)))
    with pytest.raises(httpx.HTTPStatusError):
        discover("internal", "https://issuer.test/.well-known/openid-configuration", "app", client)


def test_an_unknown_key_refreshes_the_keys_at_most_once_a_minute() -> None:
    old, new = TestIssuer(), TestIssuer()
    served: list[dict[str, Any]] = [old.jwks()]
    fetches: list[int] = []

    def fetch() -> dict[str, Any]:
        fetches.append(1)
        return served[0]

    clock = Clock()
    provider = Provider("internal", "app", old.metadata, fetch, clock)
    served[0] = new.jwks()  # the provider rotates its key

    with pytest.raises(UnknownSigningKeyError):
        provider.signing_key(new.kid)  # too soon after start-up to fetch again
    clock.now += KEY_REFRESH_INTERVAL_SECONDS
    assert provider.signing_key(new.kid).key_id == new.kid
    assert len(fetches) == 2


def caller(*permissions: str) -> AuthContext:
    return AuthContext(
        subject="s", actor_type=ActorType.INTERNAL, provider="internal", permissions=frozenset(permissions)
    )


def test_require_permission_accepts_any_listed_permission_without_hierarchy() -> None:
    def authenticate() -> AuthContext:
        raise AssertionError("not called")

    check = require_permission(authenticate, "record.read", "account.view")
    assert check(caller("account.view")).permissions == frozenset({"account.view"})
    with pytest.raises(AccessDeniedError):
        check(caller("record.write"))


@pytest.mark.parametrize(
    ("held", "status"),
    [(("record.read", "record.write"), 200), (("record.write",), 403), (("record.read",), 403), ((), 403)],
)
def test_a_route_needing_two_permissions_declares_one_dependency_for_each(held: tuple[str, ...], status: int) -> None:
    # 50-auth.md: an operation that changes records and returns them needs the write and the read permission.
    def authenticate() -> AuthContext:
        return caller(*held)

    app = FastAPI()
    install_error_handlers(app)

    @app.post(
        "/records",
        dependencies=[
            Depends(require_permission(authenticate, "record.write")),
            Depends(require_permission(authenticate, "record.read")),
        ],
    )
    def change() -> dict[str, str]:
        return {"name": "changed"}

    assert TestClient(app).post("/records").status_code == status
