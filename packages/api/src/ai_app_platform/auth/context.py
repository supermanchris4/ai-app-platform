"""Who is calling: the authentication context and actor types (specs/20-api-scaffold.md#actor-types)."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class ActorType(StrEnum):
    """What kind of actor acted, for audit records and logs."""

    INTERNAL = "internal"  # A person signed in through the internal provider
    SYSTEM = "system"  # Another system using an app-only token
    JOB = "job"  # A scheduled task of this application, with the job name as the subject


class AuthenticationError(Exception):
    """No valid token or session. Returned as 401; the reason is logged, never returned."""


class AccessDeniedError(Exception):
    """Authenticated, but a permission or the cross-site request forgery check is missing. Returned as 403."""


@dataclass(frozen=True)
class AuthContext:
    """The authenticated caller."""

    subject: str
    actor_type: ActorType
    provider: str
    # The permissions the caller holds, from the token's `roles` claim (Entra ID app roles).
    permissions: frozenset[str]
    display_name: str | None = None
    # The calling client's ID for an app-only token (azp, or appid in v1 tokens); None for people.
    client_id: str | None = None

    def holds_any(self, permissions: Iterable[str]) -> bool:
        """Whether the caller holds at least one of `permissions`."""
        return not self.permissions.isdisjoint(permissions)
