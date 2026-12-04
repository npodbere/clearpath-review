"""Sample data. Safe to run any number of times: it empties the tables and fills them again.

    uv run python -m app.seed

Checkpoint 2 seeds the people, affiliates and memberships (the "Choose who you are" list).
Submissions, flags and history are added in later checkpoints.

All emails and websites use the reserved .example domain, so nothing points at a real company.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Affiliate, Base, Membership, Role, User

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
    ("maya.chen@clearpath.example", Role.REVIEWER, None): "Reviews everything in the queue.",
    ("alex.rivera@clearpath.example", Role.REVIEWER, None): "Second reviewer: can review Jordan's work.",
    ("priya.shah@clearpath.example", Role.MARKETER, None): "Internal marketer with submissions in every state.",
    ("jordan.lee@clearpath.example", Role.MARKETER, None): "Same person, two roles: shows that people can't review their own work.",
    ("jordan.lee@clearpath.example", Role.REVIEWER, None): "Same person, two roles: shows that people can't review their own work.",
    ("sam@partners.example", Role.AFFILIATE, "LendFinder"): "Works for two partners: sees only LendFinder's work in this role.",
    ("sam@partners.example", Role.AFFILIATE, "RateScout"): "Works for two partners: sees only RateScout's work in this role.",
    ("taylor@cardcompare.example", Role.AFFILIATE, "CardCompare"): "Affiliate partner: can't see other partners' work.",
    ("morgan@homequalify.example", Role.AFFILIATE, "HomeQualify"): "Mortgage affiliate with the most compliance issues.",
}


def picker_description(email: str, role: Role, affiliate_name: str | None) -> str:
    return PICKER_DESCRIPTIONS.get((email, role, affiliate_name), "")


def reset(session: Session) -> None:
    """Empty every table. TRUNCATE also bypasses the append-only trigger on the audit trail,
    which is intended: a demo reset replaces the whole dataset, it doesn't edit history."""
    tables = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
    session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def seed(session: Session) -> None:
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


def main() -> None:
    with SessionLocal() as session:
        seed(session)
        people = session.query(User).count()
        memberships = session.query(Membership).count()
    print(f"Seeded {len(AFFILIATES)} affiliates, {people} people, {memberships} memberships.")


if __name__ == "__main__":
    main()
