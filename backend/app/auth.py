"""Who is asking: session tokens and the actor check every protected endpoint uses.

A request carries two things:
- `Authorization: Bearer <token>`: WHO you are. A signed JWT whose `sub` is the person's id.
- `X-Membership-Id: <id>`: WHICH of your roles you're using. Checked against the database on
  every request, so it can't be used to borrow someone else's role.

Endpoints never read these headers themselves: they depend on `get_actor` (or `require_role`)
and receive a checked `Actor`, or the request is stopped before the endpoint runs.

In production the token would come from SSO; only `create_token`'s caller changes.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.errors import forbidden, unauthorized, unprocessable
from app.models import Membership, Role, User

ALGORITHM = "HS256"  # the only algorithm accepted when checking (blocks "alg: none" tricks)
CLOCK_SKEW = timedelta(seconds=10)


# --- tokens ----------------------------------------------------------------------------------


def create_token(user_id: int, settings: Settings, now: datetime | None = None) -> tuple[str, datetime]:
    """A signed token for a person. Contains only their id and times: it's signed, not encrypted,
    so nothing sensitive goes in it. The role is not inside: it's chosen per request."""
    now = now or datetime.now(UTC)
    expires_at = now + timedelta(hours=settings.token_ttl_hours)
    payload = {"sub": str(user_id), "iat": now, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM), expires_at


def _user_id_from_token(token: str, settings: Settings) -> int:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "iat"]},
            leeway=CLOCK_SKEW,
        )
    except jwt.ExpiredSignatureError:
        raise unauthorized("session_expired", "Your session expired. Pick a person again.") from None
    except jwt.InvalidTokenError:
        raise unauthorized("invalid_session", "Invalid session. Pick a person again.") from None
    try:
        return int(payload["sub"])
    except (TypeError, ValueError):
        raise unauthorized("invalid_session", "Invalid session. Pick a person again.") from None


# --- the actor -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Actor:
    """The checked identity of a request: the person and the role they're acting as."""

    user_id: int
    user_name: str
    membership_id: int
    role: Role
    affiliate_id: int | None  # set only when acting as an affiliate

    @property
    def is_reviewer(self) -> bool:
        return self.role is Role.REVIEWER

    @property
    def is_affiliate(self) -> bool:
        return self.role is Role.AFFILIATE


def get_current_user(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> User:
    """Who is asking, from the token. 401 if missing, invalid, expired, or the person is gone."""
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized("sign_in_required", "Sign in required. Pick a person to continue.")
    user = session.get(User, _user_id_from_token(token.strip(), settings))
    if user is None:
        # e.g. the demo data was reset in another tab and this person no longer exists
        raise unauthorized("invalid_session", "Invalid session. Pick a person again.")
    return user


def membership_for(user: User, raw_membership_id: str | None, session: Session) -> Membership:
    if raw_membership_id is None or not raw_membership_id.strip():
        raise unprocessable("role_required", "Choose which role you're acting as (X-Membership-Id).")
    try:
        membership_id = int(raw_membership_id)
    except ValueError:
        raise unprocessable("role_required", "X-Membership-Id must be a membership id.") from None
    membership = session.get(Membership, membership_id)
    # "Doesn't exist" and "isn't yours" get the same answer, so ids can't be probed.
    if membership is None or membership.user_id != user.id:
        raise forbidden("role_not_yours", "That role isn't yours.")
    return membership


def get_actor(
    x_membership_id: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Actor:
    """The person and the role they're acting as, both checked. Use this on protected endpoints."""
    membership = membership_for(user, x_membership_id, session)
    return Actor(
        user_id=user.id,
        user_name=user.name,
        membership_id=membership.id,
        role=membership.role,
        affiliate_id=membership.affiliate_id,
    )


def require_role(*roles: Role):
    """Endpoint dependency: an actor acting in one of `roles`, otherwise 403."""
    allowed = ", ".join(r.value for r in roles)

    def dependency(actor: Actor = Depends(get_actor)) -> Actor:
        if actor.role not in roles:
            raise forbidden("wrong_role", f"This action needs the {allowed} role.")
        return actor

    return dependency
