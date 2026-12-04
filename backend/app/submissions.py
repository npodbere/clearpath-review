"""Creating and loading submissions. Endpoints call these; the rules about who may see what are
in app/permissions.py."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import Actor
from app.dates import today
from app.errors import ApiError, conflict, not_found, unprocessable
from app.models import (
    Channel,
    EventType,
    Flag,
    FlagSource,
    Product,
    ReviewEvent,
    Submission,
    SubmissionStatus,
    SubmissionVersion,
    Visibility,
)
from app.permissions import can_see, visible_submissions
from app.rules import run_rules

MAX_TITLE = 200
MAX_COPY = 10_000


@dataclass(frozen=True)
class NewSubmission:
    title: str
    product: Product
    channel: Channel
    launch_date: date
    copy_text: str
    based_on_submission_id: int | None = None


def create_submission(session: Session, actor: Actor, data: NewSubmission, *, allow_past_launch: bool = False) -> Submission:
    """Submission + version 1 + pre-check flags + audit event, committed together or not at all.
    The partner comes from the membership used, never from the request."""
    title = data.title.strip()
    if not title:
        raise unprocessable("title_blank", "Add a title.")
    if not data.copy_text.strip():
        raise unprocessable("copy_blank", "Add the marketing copy to review.")
    if not allow_past_launch and data.launch_date < today():
        raise unprocessable("launch_date_past", "The launch date can't be in the past.")
    if data.based_on_submission_id is not None:
        original = get_visible_submission(session, actor, data.based_on_submission_id)
        if original.status is not SubmissionStatus.REJECTED:
            raise conflict("not_rejected", "Only a rejected submission can be started again from its copy.")

    submission = Submission(
        title=title,
        product=data.product,
        channel=data.channel,
        submitted_by_id=actor.user_id,
        affiliate_id=actor.affiliate_id,
        launch_date=data.launch_date,
        status=SubmissionStatus.IN_REVIEW,
        current_version_no=1,
        based_on_submission_id=data.based_on_submission_id,
    )
    session.add(submission)
    session.flush()
    version = SubmissionVersion(
        submission_id=submission.id, version_no=1, copy_text=data.copy_text, created_by_id=actor.user_id
    )
    session.add(version)
    session.flush()
    for finding in run_rules(data.copy_text, data.product, data.channel, is_affiliate=actor.is_affiliate):
        session.add(
            Flag(
                version_id=version.id,
                source=FlagSource.RULE,
                rule_code=finding.rule_code,
                severity=finding.severity,
                title=finding.title,
                explanation=finding.explanation,
                suggested_fix=finding.suggested_fix,
                start_pos=finding.start,
                end_pos=finding.end,
                matched_text=finding.matched_text,
            )
        )
    session.add(
        ReviewEvent(
            submission_id=submission.id,
            version_id=version.id,
            actor_id=actor.user_id,
            acting_role=actor.role,
            event_type=EventType.SUBMITTED,
            visibility=Visibility.SHARED,
        )
    )
    session.commit()
    return submission


def get_visible_submission(session: Session, actor: Actor, submission_id: int) -> Submission:
    """The submission with its versions, or 404 if it doesn't exist OR this actor may not see it
    (the same answer, so another partner's ids can't be probed)."""
    submission = session.scalar(
        select(Submission)
        .where(Submission.id == submission_id)
        .execution_options(populate_existing=True)  # fresh, even right after creating it
        .options(
            selectinload(Submission.versions).selectinload(SubmissionVersion.created_by),
            selectinload(Submission.versions).selectinload(SubmissionVersion.flags),
            selectinload(Submission.submitted_by),
            selectinload(Submission.affiliate),
        )
    )
    if submission is None or not can_see(actor, submission):
        raise not_found("submission_not_found", "Submission not found.")
    return submission


def lock_visible_submission(session: Session, actor: Actor, submission_id: int, missing: ApiError) -> Submission:
    """The submission, locked until this transaction ends (so concurrent decisions and new
    versions queue up), or `missing` if it doesn't exist or this actor may not see it."""
    submission = session.scalar(
        select(Submission).where(Submission.id == submission_id).with_for_update().execution_options(populate_existing=True)
    )
    if submission is None or not can_see(actor, submission):
        raise missing
    return submission


def current_version(submission: Submission) -> SubmissionVersion:
    return next(v for v in submission.versions if v.version_no == submission.current_version_no)


def history(session: Session, submission: Submission, *, include_internal: bool) -> list[ReviewEvent]:
    query = (
        select(ReviewEvent)
        .where(ReviewEvent.submission_id == submission.id)
        .options(selectinload(ReviewEvent.actor))
        .order_by(ReviewEvent.created_at, ReviewEvent.id)
    )
    if not include_internal:
        query = query.where(ReviewEvent.visibility == Visibility.SHARED)
    return list(session.scalars(query))
