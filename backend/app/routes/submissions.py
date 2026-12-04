"""Submissions: create (with the pre-check), the list each role may see, and the detail.
New versions and review decisions come in later checkpoints."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import Actor, get_actor, require_role
from app.dates import today
from app.db import get_session
from app.models import (
    Channel,
    EventType,
    Flag,
    FlagSource,
    FlagStatus,
    Product,
    ReviewEvent,
    Role,
    Severity,
    Submission,
    SubmissionStatus,
    Visibility,
)
from app.permissions import allowed_actions, sees_internal
from app.queue import Due, Filters, Tab, list_rows, tab_counts
from app.versions import baseline_for, create_version
from app.submissions import (
    MAX_COPY,
    MAX_TITLE,
    NewSubmission,
    create_submission,
    current_version,
    get_visible_submission,
    history,
)

router = APIRouter(prefix="/api/submissions", tags=["submissions"])


# --- shapes ----------------------------------------------------------------------------------


class SubmissionIn(BaseModel):
    title: str = Field(max_length=MAX_TITLE)
    product: Product
    channel: Channel
    launch_date: date
    copy_text: str = Field(max_length=MAX_COPY)
    based_on_submission_id: int | None = None


class Ref(BaseModel):
    id: int
    name: str


class FlagOut(BaseModel):
    id: int
    source: FlagSource
    rule_code: str | None
    severity: Severity
    title: str
    explanation: str
    suggested_fix: str
    start: int | None  # None = applies to the whole copy
    end: int | None
    matched_text: str | None
    status: FlagStatus
    decided_by: Ref | None
    decided_at: datetime | None
    decision_reason: str | None  # removed for affiliates
    carried_over: bool


class VersionOut(BaseModel):
    version_no: int
    created_at: datetime
    created_by: Ref


class CurrentVersionOut(VersionOut):
    copy_text: str


class EventOut(BaseModel):
    id: int
    type: EventType
    actor: Ref
    acting_role: Role
    version_id: int | None
    flag_id: int | None
    note: str | None
    visibility: Visibility
    created_at: datetime


class ActionOut(BaseModel):
    allowed: bool
    reason: str | None


class SubmissionSummary(BaseModel):
    id: int
    title: str
    product: Product
    channel: Channel
    status: SubmissionStatus
    launch_date: date
    overdue: bool
    affiliate: Ref | None
    submitted_by: Ref
    current_version_no: int
    open_flags: int
    accepted_flags: int  # confirmed issues the submitter has to fix
    total_flags: int
    updated_at: datetime
    yours: bool  # you submitted it or wrote a version: you can't review it
    updated_since_you_reviewed: bool  # reviewers: a newer version than the one you last decided on


class TabCounts(BaseModel):
    needs_review: int
    waiting: int
    done: int


class BaselineOut(BaseModel):
    version_no: int
    copy_text: str


class SubmissionDetail(BaseModel):
    id: int
    title: str
    product: Product
    channel: Channel
    status: SubmissionStatus
    launch_date: date
    overdue: bool
    affiliate: Ref | None
    submitted_by: Ref
    based_on_submission_id: int | None
    created_at: datetime
    updated_at: datetime
    current_version: CurrentVersionOut
    flags: list[FlagOut]  # on the current version: whole-copy first, then in reading order
    versions: list[VersionOut]
    history: list[EventOut]
    allowed_actions: dict[str, ActionOut]
    # For "what changed": the version you last looked at, when it's older than the current one.
    baseline: BaselineOut | None


class NewVersionIn(BaseModel):
    copy_text: str = Field(max_length=MAX_COPY)
    expected_version_no: int  # the version on screen when editing started


# --- builders --------------------------------------------------------------------------------


def _ref(obj) -> Ref | None:
    return Ref(id=obj.id, name=obj.name) if obj is not None else None


def _overdue(s: Submission) -> bool:
    return s.status in (SubmissionStatus.IN_REVIEW, SubmissionStatus.CHANGES_REQUESTED) and s.launch_date < today()


def _flag_out(f: Flag, internal: bool) -> FlagOut:
    return FlagOut(
        id=f.id,
        source=f.source,
        rule_code=f.rule_code,
        severity=f.severity,
        title=f.title,
        explanation=f.explanation,
        suggested_fix=f.suggested_fix,
        start=f.start_pos,
        end=f.end_pos,
        matched_text=f.matched_text,
        status=f.status,
        decided_by=_ref(f.decided_by),
        decided_at=f.decided_at,
        decision_reason=f.decision_reason if internal else None,
        carried_over=f.carried_from_flag_id is not None,
    )


def _event_out(e: ReviewEvent) -> EventOut:
    return EventOut(
        id=e.id,
        type=e.event_type,
        actor=_ref(e.actor),
        acting_role=e.acting_role,
        version_id=e.version_id,
        flag_id=e.flag_id,
        note=e.note,
        visibility=e.visibility,
        created_at=e.created_at,
    )


def build_detail(session: Session, actor: Actor, s: Submission) -> SubmissionDetail:
    internal = sees_internal(actor)
    version = current_version(s)
    flags = sorted(version.flags, key=lambda f: (f.start_pos is not None, f.start_pos or 0, f.id))
    actions = allowed_actions(actor, s, flags)
    return SubmissionDetail(
        id=s.id,
        title=s.title,
        product=s.product,
        channel=s.channel,
        status=s.status,
        launch_date=s.launch_date,
        overdue=_overdue(s),
        affiliate=_ref(s.affiliate),
        submitted_by=_ref(s.submitted_by),
        based_on_submission_id=s.based_on_submission_id,
        created_at=s.created_at,
        updated_at=s.updated_at,
        current_version=CurrentVersionOut(
            version_no=version.version_no,
            created_at=version.created_at,
            created_by=_ref(version.created_by),
            copy_text=version.copy_text,
        ),
        flags=[_flag_out(f, internal) for f in flags],
        versions=[VersionOut(version_no=v.version_no, created_at=v.created_at, created_by=_ref(v.created_by)) for v in s.versions],
        history=[_event_out(e) for e in history(session, s, include_internal=internal)],
        allowed_actions={name: ActionOut(allowed=a.allowed, reason=a.reason) for name, a in actions.items()},
        baseline=(lambda b: BaselineOut(version_no=b.version_no, copy_text=b.copy_text) if b else None)(baseline_for(session, actor, s)),
    )


# --- endpoints -------------------------------------------------------------------------------


def _filters(
    tab: Tab | None = None,
    due: Due | None = None,
    product: Product | None = None,
    channel: Channel | None = None,
    affiliate_id: int | None = None,
    mine: bool = False,
    updated: bool = False,
) -> Filters:
    """Query parameters shared by the list and the counts."""
    return Filters(tab=tab, due=due, product=product, channel=channel, affiliate_id=affiliate_id, mine=mine, updated=updated)


@router.get("", response_model=list[SubmissionSummary])
def list_submissions(
    filters: Filters = Depends(_filters), actor: Actor = Depends(get_actor), session: Session = Depends(get_session)
) -> list[SubmissionSummary]:
    """What this role may see, filtered. Done: most recently updated first; otherwise soonest launch first."""
    return [
        SubmissionSummary(
            id=r.submission.id,
            title=r.submission.title,
            product=r.submission.product,
            channel=r.submission.channel,
            status=r.submission.status,
            launch_date=r.submission.launch_date,
            overdue=_overdue(r.submission),
            affiliate=_ref(r.submission.affiliate),
            submitted_by=_ref(r.submission.submitted_by),
            current_version_no=r.submission.current_version_no,
            open_flags=r.open_flags,
            accepted_flags=r.accepted_flags,
            total_flags=r.total_flags,
            updated_at=r.submission.updated_at,
            yours=r.yours,
            updated_since_you_reviewed=r.updated_since_you_reviewed,
        )
        for r in list_rows(session, actor, filters)
    ]


@router.get("/counts", response_model=TabCounts)
def counts(
    filters: Filters = Depends(_filters), actor: Actor = Depends(get_actor), session: Session = Depends(get_session)
) -> TabCounts:
    """How many match each tab, with the other filters applied. Same query as the list."""
    return TabCounts(**{tab.value: n for tab, n in tab_counts(session, actor, filters).items()})


@router.post("", response_model=SubmissionDetail, status_code=status.HTTP_201_CREATED)
def create(
    body: SubmissionIn,
    actor: Actor = Depends(require_role(Role.MARKETER, Role.AFFILIATE)),
    session: Session = Depends(get_session),
) -> SubmissionDetail:
    """Submit marketing copy: saves version 1 and its pre-check flags in one transaction."""
    created = create_submission(session, actor, NewSubmission(**body.model_dump()))
    return build_detail(session, actor, get_visible_submission(session, actor, created.id))


@router.post("/{submission_id}/versions", response_model=SubmissionDetail, status_code=status.HTTP_201_CREATED)
def new_version(
    submission_id: int, body: NewVersionIn, actor: Actor = Depends(get_actor), session: Session = Depends(get_session)
) -> SubmissionDetail:
    """Update the copy (during review, after a change request, or after approval): a new version,
    pre-checked again, with decisions carried over where the same rule flags the same words."""
    create_version(session, actor, submission_id, body.copy_text, body.expected_version_no)
    return build_detail(session, actor, get_visible_submission(session, actor, submission_id))


@router.get("/{submission_id}", response_model=SubmissionDetail)
def detail(submission_id: int, actor: Actor = Depends(get_actor), session: Session = Depends(get_session)) -> SubmissionDetail:
    return build_detail(session, actor, get_visible_submission(session, actor, submission_id))
