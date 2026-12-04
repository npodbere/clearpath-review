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
from app.permissions import allowed_actions, count_open, sees_internal
from app.submissions import (
    MAX_COPY,
    MAX_TITLE,
    NewSubmission,
    create_submission,
    current_version,
    get_visible_submission,
    history,
    list_visible_submissions,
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
    total_flags: int
    updated_at: datetime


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


def _detail(session: Session, actor: Actor, s: Submission) -> SubmissionDetail:
    internal = sees_internal(actor)
    version = current_version(s)
    flags = sorted(version.flags, key=lambda f: (f.start_pos is not None, f.start_pos or 0, f.id))
    actions = allowed_actions(actor, s, count_open(flags))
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
    )


# --- endpoints -------------------------------------------------------------------------------


@router.get("", response_model=list[SubmissionSummary])
def list_submissions(actor: Actor = Depends(get_actor), session: Session = Depends(get_session)) -> list[SubmissionSummary]:
    """Everything this role may see, soonest launch first. Filters come with the queue screen."""
    return [
        SubmissionSummary(
            id=s.id,
            title=s.title,
            product=s.product,
            channel=s.channel,
            status=s.status,
            launch_date=s.launch_date,
            overdue=_overdue(s),
            affiliate=_ref(s.affiliate),
            submitted_by=_ref(s.submitted_by),
            current_version_no=s.current_version_no,
            open_flags=open_flags,
            total_flags=total,
            updated_at=s.updated_at,
        )
        for s, open_flags, total in list_visible_submissions(session, actor)
    ]


@router.post("", response_model=SubmissionDetail, status_code=status.HTTP_201_CREATED)
def create(
    body: SubmissionIn,
    actor: Actor = Depends(require_role(Role.MARKETER, Role.AFFILIATE)),
    session: Session = Depends(get_session),
) -> SubmissionDetail:
    """Submit marketing copy: saves version 1 and its pre-check flags in one transaction."""
    created = create_submission(session, actor, NewSubmission(**body.model_dump()))
    return _detail(session, actor, get_visible_submission(session, actor, created.id))


@router.get("/{submission_id}", response_model=SubmissionDetail)
def detail(submission_id: int, actor: Actor = Depends(get_actor), session: Session = Depends(get_session)) -> SubmissionDetail:
    return _detail(session, actor, get_visible_submission(session, actor, submission_id))
