"""Shared test helpers: the seeded demo data and headers for acting as one of its people."""

from sqlalchemy import select

from app.auth import create_token
from app.config import get_settings
from app.models import Membership, Role, User

# The seed's submissions: Priya's email (internal, 2 flags), Sam's LendFinder landing page
# (affiliate, many flags) and Jordan's card post (internal, no flags).
PRIYA_EMAIL, SAM_LANDING, JORDAN_POST = 1, 2, 3


def as_(session, name: str, role: Role, affiliate: str | None = None) -> dict:
    """Headers for a person acting in one of their roles."""
    for m in session.scalars(select(Membership).join(User).where(User.name == name, Membership.role == role)):
        if (m.affiliate.name if m.affiliate else None) == affiliate:
            token, _ = create_token(m.user_id, get_settings())
            return {"Authorization": f"Bearer {token}", "X-Membership-Id": str(m.id)}
    raise LookupError(name)


def maya(s):
    return as_(s, "Maya Chen", Role.REVIEWER)


def priya(s):
    return as_(s, "Priya Shah", Role.MARKETER)


def sam_lendfinder(s):
    return as_(s, "Sam Ortiz", Role.AFFILIATE, "LendFinder")


def sam_ratescout(s):
    return as_(s, "Sam Ortiz", Role.AFFILIATE, "RateScout")




def alex(s):
    return as_(s, "Alex Rivera", Role.REVIEWER)
