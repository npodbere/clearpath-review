"""The demo's sample submissions, each with its history, played through the real code.

Every step calls the same functions the API does (submit, decide a flag, request changes,
approve, reject, save a new version), so flags come from the actual rules, decisions carry over
for real and the history is the real audit trail. Nothing here writes a status or a flag by hand.

Each step happens "N days ago": after it runs, the timestamps it just created are moved back by
that much (`_backdate`), so the queue, the home page and the history read like a real week.
That's the only place history is ever edited. The audit trail and versions refuse updates (see
the initial migration), so `_backdate` lifts those two blocks for its own UPDATE and puts them
back in the same transaction. It's demo data only, and the app itself never does this.

Times are relative to today, so the demo always has something overdue, launching soon and
updated since you reviewed.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.auth import Actor
from app.dates import today
from app.models import Channel, Flag, Membership, Product, Role, Submission, SubmissionVersion, User
from app.review import FlagDecision, SubmissionDecision, decide_flag, decide_submission
from app.submissions import NewSubmission, create_submission
from app.versions import create_version

# What `_backdate` moves, limited to one submission's rows: (table, column, how a row belongs to
# submission :sid).
_TIMESTAMPS = (
    ("submission", "created_at", "id = :sid"),
    ("submission", "updated_at", "id = :sid"),
    ("submission_version", "created_at", "submission_id = :sid"),
    ("flag", "created_at", "version_id IN (SELECT id FROM submission_version WHERE submission_id = :sid)"),
    ("flag", "decided_at", "version_id IN (SELECT id FROM submission_version WHERE submission_id = :sid)"),
    ("review_event", "created_at", "submission_id = :sid"),
)
# The triggers that make versions immutable and the audit trail append-only.
_LOCKED = (("submission_version", "submission_version_immutable"), ("review_event", "review_event_append_only"))
# Each step goes back at least this far, and a step's own rows are those newer than (start -
# margin): earlier steps' rows are already older than that, whatever the clock difference
# between the app and the database.
_MIN_AGO = timedelta(hours=1)
_MARGIN = timedelta(minutes=10)


def _backdate(session: Session, submission_id: int, started: datetime, ago: timedelta) -> None:
    session.commit()
    for table, trigger in _LOCKED:
        session.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}"))
    for table, column, belongs in _TIMESTAMPS:
        session.execute(
            text(f"UPDATE {table} SET {column} = {column} - :ago WHERE {column} > :since AND {belongs}"),
            {"ago": ago, "since": started - _MARGIN, "sid": submission_id},
        )
    for table, trigger in _LOCKED:
        session.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}"))
    session.commit()


def actor_for(session: Session, email: str, role: Role, affiliate: str | None = None) -> Actor:
    """Acting as one of a person's roles, as the API would after sign-in."""
    for m in session.scalars(select(Membership).join(User).where(User.email == email, Membership.role == role)):
        if (m.affiliate.name if m.affiliate else None) == affiliate:
            return Actor(user_id=m.user_id, user_name=m.user.name, membership_id=m.id, role=m.role, affiliate_id=m.affiliate_id)
    raise LookupError((email, role, affiliate))


class Story:
    """One submission and what happens to it, step by step, oldest first."""

    def __init__(self, session: Session):
        self.session = session
        self.submission: Submission | None = None

    def _step(self, days_ago: float, action: Callable[[], None]) -> "Story":
        """Run one step, then move what it wrote `days_ago` back (0: leave it at "just now")."""
        ago = timedelta(days=days_ago)
        assert days_ago == 0 or ago >= _MIN_AGO, "a step is now, or at least an hour ago"
        started = datetime.now(UTC)
        action()
        if days_ago:
            _backdate(self.session, self.submission.id, started, ago)
        self.session.refresh(self.submission)
        return self

    @property
    def _version(self) -> int:
        return self.submission.current_version_no

    def submit(self, days_ago: float, by: Actor, title: str, product: Product, channel: Channel, launch_in: int, copy: str, based_on: "Story | None" = None) -> "Story":
        def act():
            data = NewSubmission(
                title=title,
                product=product,
                channel=channel,
                launch_date=today() + timedelta(days=launch_in),
                copy_text=copy,
                based_on_submission_id=based_on.submission.id if based_on else None,
            )
            self.submission = create_submission(self.session, by, data, allow_past_launch=True)

        return self._step(days_ago, act)

    def decide(self, days_ago: float, by: Actor, decisions: dict[str, FlagDecision | str]) -> "Story":
        """Decide every flag of these rules on the current version: accept, or a dismissal reason."""

        def act():
            version = self.session.scalar(
                select(SubmissionVersion).where(SubmissionVersion.submission_id == self.submission.id, SubmissionVersion.version_no == self._version)
            )
            flags = list(self.session.scalars(select(Flag).where(Flag.version_id == version.id).order_by(Flag.id)))
            for rule_code, decision in decisions.items():
                matching = [f for f in flags if f.rule_code == rule_code]
                assert matching, f"{self.submission.title}: no {rule_code} flag on v{self._version}"
                for flag in matching:
                    if decision is FlagDecision.ACCEPT:
                        decide_flag(self.session, by, flag.id, FlagDecision.ACCEPT, None, self._version)
                    else:
                        decide_flag(self.session, by, flag.id, FlagDecision.DISMISS, decision, self._version)

        return self._step(days_ago, act)

    def request_changes(self, days_ago: float, by: Actor, note: str, internal: str | None = None) -> "Story":
        return self._step(days_ago, lambda: decide_submission(self.session, by, self.submission.id, SubmissionDecision.REQUEST_CHANGES, self._version, note, internal))

    def approve(self, days_ago: float, by: Actor, note: str | None = None) -> "Story":
        return self._step(days_ago, lambda: decide_submission(self.session, by, self.submission.id, SubmissionDecision.APPROVE, self._version, note, None))

    def reject(self, days_ago: float, by: Actor, note: str, internal: str | None = None) -> "Story":
        return self._step(days_ago, lambda: decide_submission(self.session, by, self.submission.id, SubmissionDecision.REJECT, self._version, note, internal))

    def new_version(self, days_ago: float, by: Actor, copy: str) -> "Story":
        return self._step(days_ago, lambda: create_version(self.session, by, self.submission.id, copy, self._version))


ACCEPT = FlagDecision.ACCEPT


def core_stories(session: Session) -> None:
    """The first three, just submitted (not backdated): also the data the backend tests use."""
    priya = actor_for(session, "priya.shah@clearpath.example", Role.MARKETER)
    sam_lendfinder = actor_for(session, "sam@partners.example", Role.AFFILIATE, "LendFinder")
    jordan = actor_for(session, "jordan.lee@clearpath.example", Role.MARKETER)

    # 1. Two open flags, launching in 2 days.
    Story(session).submit(
        0, priya, "Spring debt consolidation email", Product.PERSONAL_LOAN, Channel.EMAIL, 2,
        "Consolidate your debt this spring. Rates as low as 5.99%. Act now!\n"
        "All loans are subject to credit approval.",
    )
    # 2. A partner page with many problems, launching tomorrow.
    Story(session).submit(
        0, sam_lendfinder, "LendFinder personal loan landing page", Product.PERSONAL_LOAN, Channel.LANDING_PAGE, 1,
        "Guaranteed approval with no credit check! Borrow up to $40,000 and pay just $199/month.",
    )
    # 3. Nothing flagged, but a person still approves it; nobody reviews their own work.
    Story(session).submit(
        0, jordan, "Rewards card social post", Product.CREDIT_CARD, Channel.SOCIAL, 6,
        "Earn 2% cash back on every purchase with the ClearPath Rewards Card. See rates and fees.",
    )


def more_stories(session: Session) -> None:
    """Ten more, with history: every status, a resubmission, a restart, overdue work, and enough
    confirmed issues for "recurring issues"."""
    maya = actor_for(session, "maya.chen@clearpath.example", Role.REVIEWER)
    alex = actor_for(session, "alex.rivera@clearpath.example", Role.REVIEWER)
    priya = actor_for(session, "priya.shah@clearpath.example", Role.MARKETER)
    jordan = actor_for(session, "jordan.lee@clearpath.example", Role.MARKETER)
    sam_lendfinder = actor_for(session, "sam@partners.example", Role.AFFILIATE, "LendFinder")
    sam_ratescout = actor_for(session, "sam@partners.example", Role.AFFILIATE, "RateScout")
    taylor = actor_for(session, "taylor@cardcompare.example", Role.AFFILIATE, "CardCompare")
    morgan = actor_for(session, "morgan@homequalify.example", Role.AFFILIATE, "HomeQualify")

    # 4. Waiting on Priya: the go-to rate isn't an APR.
    (
        Story(session)
        .submit(
            4, priya, "Balance transfer email", Product.CREDIT_CARD, Channel.EMAIL, 5,
            "Move your balance and pay 0% intro APR for 15 months. After that, 19.99% variable.\n"
            "See rates and fees.",
        )
        .decide(2, maya, {"RATE_NEEDS_APR": ACCEPT})
        .request_changes(2, maya, 'State the rate after the intro period as an APR: "19.99% variable APR".')
    )

    # 5. Sent back, then resubmitted yesterday: "updated since you reviewed" for Maya, with
    #    "what changed", and the dismissal on the unchanged "Limited time offer" carried over.
    (
        Story(session)
        .submit(
            6, taylor, "Rewards card comparison page", Product.CREDIT_CARD, Channel.LANDING_PAGE, 3,
            "Compare the best cash back cards. You're pre-approved for the ClearPath Rewards Card "
            "with 2% cash back. Limited time offer.\n"
            "See rates and fees.",
        )
        .decide(5, maya, {
            "AFFILIATE_DISCLOSURE": ACCEPT,
            "PREAPPROVED_VS_PREQUAL": ACCEPT,
            "URGENCY_NO_DATE": "The end date is on the page banner, approved with the campaign.",
        })
        .request_changes(5, maya, 'Add the advertising disclosure and replace "pre-approved" with "see if you prequalify".')
        .new_version(
            1, taylor,
            "Advertising partner of ClearPath Financial. Compare the best cash back cards. See if you "
            "prequalify for the ClearPath Rewards Card with 2% cash back. Limited time offer.\n"
            "See rates and fees.",
        )
    )

    # 6. Overdue: launched 2 days ago and still not reviewed. The partner with the most issues.
    Story(session).submit(
        5, morgan, "Mortgage prequalification display ad", Product.MORTGAGE_PREQUAL, Channel.DISPLAY, -2,
        "Get pre-approved for your dream home in minutes! Rates from 6.25%. Act fast.",
    )

    # 7. Rejected: promises approval to everyone. Final, so Morgan starts again (8).
    rejected = (
        Story(session)
        .submit(
            10, morgan, "Homebuyer congratulations email", Product.MORTGAGE_PREQUAL, Channel.EMAIL, 12,
            "Congratulations, you've been approved for a home loan! Everyone is approved. Rates as low as 5.5%.\n"
            "Advertising partner of ClearPath Financial.",
        )
        .decide(8, maya, {"NO_GUARANTEE": ACCEPT, "PREAPPROVED_VS_PREQUAL": ACCEPT})
        .reject(
            8, maya,
            "This promises approval to everyone and reads as a firm offer. Please start again with prequalification wording.",
            internal="Second promise-of-approval piece from HomeQualify this month.",
        )
    )

    # 8. Started again from 7, with compliant copy: nothing flagged.
    Story(session).submit(
        1, morgan, "Homebuyer prequalification email", Product.MORTGAGE_PREQUAL, Channel.EMAIL, 12,
        "See if you prequalify for a home loan in minutes. Checking won't affect your credit score.\n"
        "Advertising partner of ClearPath Financial. ClearPath Financial, NMLS #000000. "
        "Prequalification is not a commitment to lend.",
        based_on=rejected,
    )

    # 9. A full round: sent back by Alex, fixed, approved.
    (
        Story(session)
        .submit(
            14, sam_ratescout, "RateScout personal loan rates post", Product.PERSONAL_LOAN, Channel.SOCIAL, 7,
            "Personal loans from 7.99% APR. Pay off your cards faster with 36-month terms.\n"
            "All loans are subject to credit approval.",
        )
        .decide(13, alex, {"AFFILIATE_DISCLOSURE": ACCEPT, "PAYMENT_TRIGGER": ACCEPT})
        .request_changes(13, alex, "Add the advertising disclosure, and state the APR with the 36-month term.")
        .new_version(
            11, sam_ratescout,
            "Advertising partner of ClearPath Financial. Personal loans from 7.99% APR. Pay off your "
            "cards faster with terms up to 60 months at 7.99%-24.99% APR.\n"
            "All loans are subject to credit approval.",
        )
        .approve(10, alex)
    )

    # 10. Approved first time: the one flag dismissed, with the reason (staff-only).
    (
        Story(session)
        .submit(
            9, priya, "Personal loan rate check page", Product.PERSONAL_LOAN, Channel.LANDING_PAGE, -3,
            "Check your rate in minutes. Fixed rates from 8.49%.*\n"
            "*8.49%-29.99% APR with autopay. All loans are subject to credit approval.",
        )
        .decide(8, maya, {"RATE_NEEDS_APR": "The APR range is in the footnote on the same screen."})
        .approve(8, maya, "Approved. Keep the footnote visible on mobile.")
    )

    # 11. Overdue and waiting on Jordan; reviewed by Alex (nobody reviews their own work).
    (
        Story(session)
        .submit(
            6, jordan, "First-time homebuyer blog post", Product.MORTGAGE_PREQUAL, Channel.LANDING_PAGE, -1,
            "Thinking about buying? See if you prequalify for a mortgage in minutes, with no impact to your credit score.",
        )
        .decide(4, alex, {"MISSING_DISCLOSURE": ACCEPT})
        .request_changes(4, alex, "Add the NMLS disclosure line before this goes live.")
    )

    # 12. Waiting on Sam (LendFinder), launching in 2 days.
    (
        Story(session)
        .submit(
            3, sam_lendfinder, "LendFinder monthly payment social ad", Product.PERSONAL_LOAN, Channel.SOCIAL, 2,
            "Borrow $10,000 and pay just $199/month. No credit check to see your rate!\n"
            "Advertising partner of ClearPath Financial. All loans are subject to credit approval.",
        )
        .decide(2, maya, {"PAYMENT_TRIGGER": ACCEPT, "NO_CREDIT_CHECK": ACCEPT})
        .request_changes(
            2, maya,
            'Put the APR in the same sentence as the $199/month payment, and say "checking your rate won\'t affect your credit score" instead.',
            internal="LendFinder used the no-credit-check line on their landing page too.",
        )
    )

    # 13. Three weeks ago: sent back, fixed, approved.
    (
        Story(session)
        .submit(
            21, taylor, "Holiday cash back email", Product.CREDIT_CARD, Channel.EMAIL, -14,
            "Holiday bonus: 3% cash back on gifts. Hurry, this deal won't last!\n"
            "See rates and fees.",
        )
        .decide(20, maya, {"AFFILIATE_DISCLOSURE": ACCEPT, "URGENCY_NO_DATE": ACCEPT})
        .request_changes(20, maya, "Add the advertising disclosure and the date the bonus ends.")
        .new_version(
            19, taylor,
            "Advertising partner of ClearPath Financial. Holiday bonus: 3% cash back on gifts through Dec 31.\n"
            "See rates and fees.",
        )
        .approve(18, maya)
    )
