"""Review decisions: on one flag (accept / dismiss / reopen) and on the submission (approve /
request changes / reject). Each call checks the same permission functions the detail reports,
locks the submission row so two reviewers can't decide on a stale view at once, and writes its
audit events in the same transaction."""

import enum
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Actor
from app.errors import ApiError, conflict, not_found, unprocessable
from app.models import (
    EventType,
    Flag,
    FlagStatus,
    ReviewEvent,
    Submission,
    SubmissionStatus,
    SubmissionVersion,
    Visibility,
)
from app.permissions import approve_check, can_see, review_check, reviewer_check

MAX_NOTE = 4_000


class FlagDecision(enum.StrEnum):
    ACCEPT = "accept"
    DISMISS = "dismiss"
    REOPEN = "reopen"


class SubmissionDecision(enum.StrEnum):
    APPROVE = "approve"
    REQUEST_CHANGES = "request_changes"
    REJECT = "reject"


RESULT = {
    SubmissionDecision.APPROVE: SubmissionStatus.APPROVED,
    SubmissionDecision.REQUEST_CHANGES: SubmissionStatus.CHANGES_REQUESTED,
    SubmissionDecision.REJECT: SubmissionStatus.REJECTED,
}


def _text(value: str | None) -> str | None:
    """A note as written, or None when it's empty or only whitespace."""
    return value.strip() if value and value.strip() else None


def _lock_submission(session: Session, actor: Actor, submission_id: int, missing: ApiError) -> Submission:
    """The submission, locked until this transaction ends, or 404 if it doesn't exist or this
    actor may not see it."""
    submission = session.scalar(
        select(Submission).where(Submission.id == submission_id).with_for_update().execution_options(populate_existing=True)
    )
    if submission is None or not can_see(actor, submission):
        raise missing
    return submission


def _check_version(submission: Submission, expected_version_no: int) -> None:
    if expected_version_no != submission.current_version_no:
        raise conflict(
            "stale_version",
            f"It was updated to v{submission.current_version_no} while you were reviewing. Reload to see the latest.",
        )


def _event(submission: Submission, actor: Actor, event_type: EventType, visibility: Visibility, *, version_id: int | None = None, flag_id: int | None = None, note: str | None = None) -> ReviewEvent:
    return ReviewEvent(
        submission_id=submission.id,
        version_id=version_id,
        actor_id=actor.user_id,
        acting_role=actor.role,
        event_type=event_type,
        flag_id=flag_id,
        note=note,
        visibility=visibility,
    )


def decide_flag(session: Session, actor: Actor, flag_id: int, decision: FlagDecision, reason: str | None, expected_version_no: int) -> int:
    """Apply one flag decision; returns the submission id. Repeating the same decision changes
    nothing and logs nothing, so autosave retries are safe."""
    missing = not_found("flag_not_found", "Flag not found.")  # also for flags this actor may not see
    flag = session.get(Flag, flag_id)
    if flag is None:
        raise missing
    version = session.get(SubmissionVersion, flag.version_id)
    submission = _lock_submission(session, actor, version.submission_id, missing)
    reviewer_check(actor, submission).enforce()
    _check_version(submission, expected_version_no)
    if version.version_no != submission.current_version_no:
        raise conflict("stale_version", "That flag is on an older version. Reload to see the latest.")

    session.refresh(flag)  # read it again now that the submission is locked
    if _already(flag, decision, _text(reason)):
        # e.g. a retry after the first response was lost, even if the review has moved on since:
        # the same answer, nothing logged.
        session.rollback()  # release the lock
        return submission.id
    review_check(actor, submission).enforce()  # changing a flag needs the submission in review
    now = datetime.now(UTC)
    if decision is FlagDecision.ACCEPT:
        if flag.status is not FlagStatus.ACCEPTED:
            flag.status, flag.decided_by_id, flag.decided_at, flag.decision_reason = FlagStatus.ACCEPTED, actor.user_id, now, None
            # Shared: an accepted flag is feedback the submitter has to act on.
            session.add(_event(submission, actor, EventType.FLAG_ACCEPTED, Visibility.SHARED, version_id=version.id, flag_id=flag.id))
    elif decision is FlagDecision.DISMISS:
        why = _text(reason)
        if why is None:
            raise unprocessable("reason_required", "Say why you're dismissing this flag.")
        if not (flag.status is FlagStatus.DISMISSED and flag.decision_reason == why):
            flag.status, flag.decided_by_id, flag.decided_at, flag.decision_reason = FlagStatus.DISMISSED, actor.user_id, now, why
            # Internal: the reason is for compliance, not for the submitter.
            session.add(_event(submission, actor, EventType.FLAG_DISMISSED, Visibility.INTERNAL, version_id=version.id, flag_id=flag.id, note=why))
    elif flag.status is not FlagStatus.OPEN:
        flag.status, flag.decided_by_id, flag.decided_at, flag.decision_reason = FlagStatus.OPEN, None, None, None
        session.add(_event(submission, actor, EventType.FLAG_REOPENED, Visibility.INTERNAL, version_id=version.id, flag_id=flag.id))
    session.commit()
    return submission.id


def _already(flag: Flag, decision: FlagDecision, reason: str | None) -> bool:
    """Is the flag already in the state this decision asks for?"""
    if decision is FlagDecision.ACCEPT:
        return flag.status is FlagStatus.ACCEPTED
    if decision is FlagDecision.DISMISS:
        return flag.status is FlagStatus.DISMISSED and reason is not None and flag.decision_reason == reason
    return flag.status is FlagStatus.OPEN


def decide_submission(
    session: Session,
    actor: Actor,
    submission_id: int,
    decision: SubmissionDecision,
    expected_version_no: int,
    shared_note: str | None,
    internal_note: str | None,
) -> None:
    submission = _lock_submission(session, actor, submission_id, not_found("submission_not_found", "Submission not found."))
    if submission.status is RESULT[decision]:
        # Already decided this way, e.g. a retry after the first response was lost: the same
        # answer, with nothing new logged. The usual checks still apply.
        reviewer_check(actor, submission).enforce()
        _check_version(submission, expected_version_no)
        session.rollback()  # release the lock
        return
    review_check(actor, submission).enforce()
    _check_version(submission, expected_version_no)
    version = session.scalar(
        select(SubmissionVersion).where(
            SubmissionVersion.submission_id == submission.id,
            SubmissionVersion.version_no == submission.current_version_no,
        )
    )
    flags = list(session.scalars(select(Flag).where(Flag.version_id == version.id)))
    shared, internal = _text(shared_note), _text(internal_note)

    if decision is SubmissionDecision.APPROVE:
        approve_check(actor, submission, flags).enforce()
        submission.status, event_type = SubmissionStatus.APPROVED, EventType.APPROVED
    elif decision is SubmissionDecision.REQUEST_CHANGES:
        if shared is None and not any(f.status is FlagStatus.ACCEPTED for f in flags):
            raise unprocessable("feedback_required", "Accept at least one flag or add a note, so they know what to change.")
        submission.status, event_type = SubmissionStatus.CHANGES_REQUESTED, EventType.CHANGES_REQUESTED
    else:
        if shared is None:
            raise unprocessable("reason_required", "Add a note saying why it's rejected.")
        submission.status, event_type = SubmissionStatus.REJECTED, EventType.REJECTED

    session.add(_event(submission, actor, event_type, Visibility.SHARED, version_id=version.id, note=shared))
    if internal:
        session.add(_event(submission, actor, EventType.COMMENT, Visibility.INTERNAL, version_id=version.id, note=internal))
    session.commit()
