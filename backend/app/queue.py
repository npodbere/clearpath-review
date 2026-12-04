"""Filtering the submission list. The list, the tab counts and (later) the dashboard cards all
use `filter_clauses`, so a count can never disagree with the list it links to."""

import enum
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import ColumnElement, and_, case, exists, false, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth import Actor
from app.dates import today
from app.models import Channel, Flag, FlagStatus, Product, Role, Submission, SubmissionStatus, SubmissionVersion
from app.permissions import visible_submissions
from app.versions import last_reviewed_version_subquery


class Tab(enum.StrEnum):
    NEEDS_REVIEW = "needs_review"  # in review
    WAITING = "waiting"  # changes requested: waiting on the submitter
    DONE = "done"  # approved, rejected or withdrawn


class Due(enum.StrEnum):
    OVERDUE = "overdue"  # launch date passed, still in progress
    NEXT_3_DAYS = "next_3_days"  # today through 3 days from now
    THIS_WEEK = "this_week"  # today through 7 days from now
    LATER = "later"  # more than 7 days away


TAB_STATUSES: dict[Tab, tuple[SubmissionStatus, ...]] = {
    Tab.NEEDS_REVIEW: (SubmissionStatus.IN_REVIEW,),
    Tab.WAITING: (SubmissionStatus.CHANGES_REQUESTED,),
    Tab.DONE: (SubmissionStatus.APPROVED, SubmissionStatus.REJECTED, SubmissionStatus.WITHDRAWN),
}
IN_PROGRESS = (SubmissionStatus.IN_REVIEW, SubmissionStatus.CHANGES_REQUESTED)


@dataclass(frozen=True)
class Filters:
    tab: Tab | None = None
    due: Due | None = None
    product: Product | None = None
    channel: Channel | None = None
    affiliate_id: int | None = None
    mine: bool = False


@dataclass(frozen=True)
class Row:
    submission: Submission
    open_flags: int
    accepted_flags: int
    total_flags: int
    yours: bool
    updated_since_you_reviewed: bool


def _authored_by(user_id: int) -> ColumnElement[bool]:
    """Submitted it, or wrote any version of it."""
    wrote_a_version = exists().where(SubmissionVersion.submission_id == Submission.id, SubmissionVersion.created_by_id == user_id)
    return or_(Submission.submitted_by_id == user_id, wrote_a_version)


def filter_clauses(actor: Actor, f: Filters, *, include_tab: bool = True) -> list[ColumnElement[bool]]:
    """WHERE clauses for these filters, always limited to what this actor may see."""
    clauses = [visible_submissions(actor)]
    if include_tab and f.tab:
        clauses.append(Submission.status.in_(TAB_STATUSES[f.tab]))
    if f.due:
        day = today()
        clauses.append(
            {
                Due.OVERDUE: and_(Submission.launch_date < day, Submission.status.in_(IN_PROGRESS)),
                Due.NEXT_3_DAYS: Submission.launch_date.between(day, day + timedelta(days=3)),
                Due.THIS_WEEK: Submission.launch_date.between(day, day + timedelta(days=7)),
                Due.LATER: Submission.launch_date > day + timedelta(days=7),
            }[f.due]
        )
    if f.product:
        clauses.append(Submission.product == f.product)
    if f.channel:
        clauses.append(Submission.channel == f.channel)
    if f.affiliate_id is not None:
        clauses.append(Submission.affiliate_id == f.affiliate_id)
    if f.mine:
        clauses.append(_authored_by(actor.user_id))
    return clauses


def list_rows(session: Session, actor: Actor, f: Filters) -> list[Row]:
    """Matching submissions with flag counts on their current version. Done: most recently
    updated first. Everything else: soonest launch first (so overdue comes first)."""
    counts = (
        select(
            SubmissionVersion.submission_id.label("submission_id"),
            func.count(Flag.id).filter(Flag.status == FlagStatus.OPEN).label("open_flags"),
            func.count(Flag.id).filter(Flag.status == FlagStatus.ACCEPTED).label("accepted_flags"),
            func.count(Flag.id).label("total_flags"),
        )
        .join(Submission, Submission.id == SubmissionVersion.submission_id)
        .outerjoin(Flag, Flag.version_id == SubmissionVersion.id)
        .where(SubmissionVersion.version_no == Submission.current_version_no)
        .group_by(SubmissionVersion.submission_id)
        .subquery()
    )
    order = (Submission.updated_at.desc(), Submission.id.desc()) if f.tab is Tab.DONE else (Submission.launch_date, Submission.id)
    reviewed = last_reviewed_version_subquery(actor)
    updated_since = (reviewed.c.version_no < Submission.current_version_no) if actor.role is Role.REVIEWER else false()
    rows = session.execute(
        select(
            Submission,
            func.coalesce(counts.c.open_flags, 0),
            func.coalesce(counts.c.accepted_flags, 0),
            func.coalesce(counts.c.total_flags, 0),
            _authored_by(actor.user_id),
            func.coalesce(updated_since, False),
        )
        .outerjoin(counts, counts.c.submission_id == Submission.id)
        .outerjoin(reviewed, reviewed.c.submission_id == Submission.id)
        .where(*filter_clauses(actor, f))
        .options(selectinload(Submission.submitted_by), selectinload(Submission.affiliate))
        .order_by(*order)
    ).all()
    return [Row(s, open_, accepted, total, bool(yours), bool(updated)) for s, open_, accepted, total, yours, updated in rows]


def tab_counts(session: Session, actor: Actor, f: Filters) -> dict[Tab, int]:
    """How many match each tab with the other filters applied: the numbers on the tabs."""
    columns = [
        func.count(case((Submission.status.in_(statuses), 1))).label(tab.value) for tab, statuses in TAB_STATUSES.items()
    ]
    row = session.execute(select(*columns).where(*filter_clauses(actor, f, include_tab=False))).one()
    return {tab: getattr(row, tab.value) for tab in TAB_STATUSES}


