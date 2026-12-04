"""Picking who you are (the demo's sign-in), who you are now, and resetting the demo data.

Two endpoints are open on purpose, because a token can't be needed to get one:
- GET /api/memberships: the "Choose who you are" list
- POST /api/session: picking a person returns their token
They and the demo reset exist only with DEMO_MODE on; without it they answer 404, and SSO
would issue the tokens. Everything else requires a token either way.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import Actor, membership_for, create_token, get_actor, get_current_user
from app.config import Settings, get_settings
from app.db import get_session
from app.errors import not_found
from app.models import Membership, Role, User
from app.seed import picker_description, seed

router = APIRouter(prefix="/api", tags=["session"])


def require_demo_mode(settings: Settings = Depends(get_settings)) -> None:
    """Demo-only endpoints don't exist unless DEMO_MODE is on."""
    if not settings.demo_mode:
        raise not_found("demo_disabled", "Not available: demo sign-in is turned off.")


demo_only = [Depends(require_demo_mode)]


# --- response shapes (no emails: the picker shows names and roles only) ----------------------


class AffiliateOut(BaseModel):
    id: int
    name: str


class MembershipOut(BaseModel):
    membership_id: int
    user_id: int
    name: str
    role: Role
    affiliate: AffiliateOut | None
    description: str


class PersonOut(BaseModel):
    id: int
    name: str


class SessionIn(BaseModel):
    user_id: int


class SessionOut(BaseModel):
    token: str
    expires_at: datetime
    user: PersonOut


class MeOut(BaseModel):
    user: PersonOut
    memberships: list[MembershipOut]
    acting_as: MembershipOut | None


class ResetOut(BaseModel):
    ok: bool


def _membership_out(m: Membership) -> MembershipOut:
    affiliate = AffiliateOut(id=m.affiliate.id, name=m.affiliate.name) if m.affiliate else None
    return MembershipOut(
        membership_id=m.id,
        user_id=m.user.id,
        name=m.user.name,
        role=m.role,
        affiliate=affiliate,
        description=picker_description(m.user.email, m.role, m.affiliate.name if m.affiliate else None),
    )


def _all_memberships(session: Session, user_id: int | None = None) -> list[Membership]:
    query = select(Membership).options(selectinload(Membership.user), selectinload(Membership.affiliate))
    if user_id is not None:
        query = query.where(Membership.user_id == user_id)
    return list(session.scalars(query.order_by(Membership.id)))


# --- endpoints -------------------------------------------------------------------------------


@router.get("/memberships", response_model=list[MembershipOut], dependencies=demo_only)
def list_memberships(session: Session = Depends(get_session)) -> list[MembershipOut]:
    """The "Choose who you are" list. Open: it's needed before anyone has a token."""
    return [_membership_out(m) for m in _all_memberships(session)]


@router.post("/session", response_model=SessionOut, dependencies=demo_only)
def create_session(
    body: SessionIn,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    """Demo sign-in: picking a person returns a signed token for them (8 hours)."""
    user = session.get(User, body.user_id)
    if user is None:
        raise not_found("person_not_found", "That person doesn't exist. Reload the list and pick again.")
    token, expires_at = create_token(user.id, settings)
    return SessionOut(token=token, expires_at=expires_at, user=PersonOut(id=user.id, name=user.name))


@router.get("/me", response_model=MeOut)
def me(
    x_membership_id: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> MeOut:
    """Who you are and all your roles. The role header is optional here (and only here): without
    it the frontend can offer the choice; with it, `acting_as` says which role is active."""
    acting_as = None
    if x_membership_id is not None:
        acting_as = _membership_out(membership_for(user, x_membership_id, session))
    return MeOut(
        user=PersonOut(id=user.id, name=user.name),
        memberships=[_membership_out(m) for m in _all_memberships(session, user.id)],
        acting_as=acting_as,
    )


@router.post("/demo/reset", response_model=ResetOut, dependencies=demo_only)
def reset_demo(_: Actor = Depends(get_actor), session: Session = Depends(get_session)) -> ResetOut:
    """Restore the sample data. Ids are reseeded in the same order, so current sessions stay valid."""
    seed(session)
    return ResetOut(ok=True)
