"""Sample data. Safe to run any number of times: it empties the tables and fills them again.

    uv run python -m app.seed             # always: empties the tables and seeds again
    uv run python -m app.seed --if-empty  # only when there are no people yet (used on deploy)

People, affiliates and memberships (the "Choose who you are" list), then the sample
submissions with their history, played through the real code (app/sample_stories.py).

All emails and websites use the reserved .example domain, so nothing points at a real company.
"""

import sys
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Affiliate, Base, Membership, Role, Submission, User
from app.sample_stories import core_stories, more_stories

AFFILIATES = [
    ("LendFinder", "https://lendfinder.example"),
    ("RateScout", "https://ratescout.example"),
    ("CardCompare", "https://cardcompare.example"),
    ("HomeQualify", "https://homequalify.example"),
]

# (name, email, [(role, affiliate name or None), ...])
PEOPLE: list[tuple[str, str, list[tuple[Role, str | None]]]] = [
    ("Maya Chen", "maya.chen@clearpath.example", [(Role.REVIEWER, None)]),
    ("Alex Rivera", "alex.rivera@clearpath.example", [(Role.REVIEWER, None)]),
    ("Priya Shah", "priya.shah@clearpath.example", [(Role.MARKETER, None)]),
    # Same person, two roles: shows that nobody can review their own work.
    ("Jordan Lee", "jordan.lee@clearpath.example", [(Role.MARKETER, None), (Role.REVIEWER, None)]),
    # Works for two affiliate partners with one email: shows per-partner data isolation.
    ("Sam Ortiz", "sam@partners.example", [(Role.AFFILIATE, "LendFinder"), (Role.AFFILIATE, "RateScout")]),
    ("Taylor Brooks", "taylor@cardcompare.example", [(Role.AFFILIATE, "CardCompare")]),
    ("Morgan Diaz", "morgan@homequalify.example", [(Role.AFFILIATE, "HomeQualify")]),
]


# One line per picker entry, keyed by (email, role, affiliate name). Demo-only text: it describes
# what each sample person is there to show, so it lives with the sample data, not in the schema.
PICKER_DESCRIPTIONS: dict[tuple[str, Role, str | None], str] = {
    ("maya.chen@clearpath.example", Role.REVIEWER, None): "Reviews everything in the queue. Has a resubmission waiting for her and recurring issues to coach on.",
    ("alex.rivera@clearpath.example", Role.REVIEWER, None): "Second reviewer: reviews Jordan's work, since nobody reviews their own.",
    ("priya.shah@clearpath.example", Role.MARKETER, None): "Internal marketer: one in review, one waiting on her changes, one approved.",
    ("jordan.lee@clearpath.example", Role.MARKETER, None): "Same person, two roles: shows that people can't review their own work.",
    ("jordan.lee@clearpath.example", Role.REVIEWER, None): "Same person, two roles: shows that people can't review their own work.",
    ("sam@partners.example", Role.AFFILIATE, "LendFinder"): "Works for two partners: sees only LendFinder's work in this role.",
    ("sam@partners.example", Role.AFFILIATE, "RateScout"): "Works for two partners: sees only RateScout's work in this role.",
    ("taylor@cardcompare.example", Role.AFFILIATE, "CardCompare"): "Affiliate partner who resubmitted a page after review. Can't see other partners' work.",
    ("morgan@homequalify.example", Role.AFFILIATE, "HomeQualify"): "Mortgage affiliate with the most issues: an overdue ad, and a rejected email started again.",
}


def picker_description(email: str, role: Role, affiliate_name: str | None) -> str:
    return PICKER_DESCRIPTIONS.get((email, role, affiliate_name), "")


def reset(session: Session) -> None:
    """Empty every table. TRUNCATE also bypasses the append-only trigger on the audit trail,
    which is intended: a demo reset replaces the whole dataset, it doesn't edit history."""
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def seed(session: Session, *, with_history: bool = True) -> None:
    """Everything, from empty. `with_history=False` keeps only the first three submissions, just
    submitted: the small, fixed data the backend tests are written against."""
    reset(session)

    affiliates = {name: Affiliate(name=name, website=site) for name, site in AFFILIATES}
    session.add_all(affiliates.values())

    for name, email, roles in PEOPLE:
        user = User(name=name, email=email)
        user.memberships = [
            Membership(role=role, affiliate=affiliates[aff] if aff else None) for role, aff in roles
        ]
        session.add(user)

    session.commit()

    core_stories(session)
    if with_history:
        more_stories(session)


def seed_if_empty(session: Session) -> bool:
    """Seed only a database with no people yet. Used on every container start, so a restart or a
    redeploy never wipes what people did in the demo. Returns whether it seeded."""
    if session.query(User).first() is not None:
        return False
    seed(session)
    return True


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    with SessionLocal() as session:
        if "--if-empty" in args and not seed_if_empty(session):
            print("Demo data already present: not seeding.")
            return
        if "--if-empty" not in args:
            seed(session)
        people = session.query(User).count()
        memberships = session.query(Membership).count()
        submissions = session.query(Submission).count()
    print(f"Seeded {len(AFFILIATES)} affiliates, {people} people, {memberships} memberships, {submissions} submissions.")


if __name__ == "__main__":
    main()
