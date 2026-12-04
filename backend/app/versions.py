"""New versions of a submission's copy (an update during review, or a resubmission), and the
version each person last reviewed, for "what changed since you last looked".

A new version is never an edit: versions are immutable (flags point at character positions in
one fixed text), so changing the copy always saves a new version and runs the pre-check again.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from sqlalchemy import ColumnElement, false, func, select
from sqlalchemy.orm import Session

from app.auth import Actor
from app.errors import conflict, not_found, unprocessable
from app.models import (
    EventType,
    Flag,
    FlagSource,
    FlagStatus,
    ReviewEvent,
    Role,
    Submission,
    SubmissionStatus,
    SubmissionVersion,
    Visibility,
)
from app.permissions import update_check
from app.rules import run_rules
from app.submissions import lock_visible_submission

# A reviewer has "reviewed" a version when they did anything on it as a reviewer: decided a flag
# or the submission, reopened a flag, or left an internal note. Any of these shows they looked at
# that version's copy, which is what "updated since you reviewed" compares against.
REVIEW_EVENTS = (
    EventType.FLAG_ACCEPTED,
    EventType.FLAG_DISMISSED,
    EventType.FLAG_REOPENED,
    EventType.CHANGES_REQUESTED,
    EventType.APPROVED,
    EventType.REJECTED,
    EventType.COMMENT,
)
# For the submitter, the version the last review decision was made on.
DECISION_EVENTS = (EventType.CHANGES_REQUESTED, EventType.APPROVED, EventType.REJECTED)


def _same_copy(a: str, b: str) -> bool:
    """Equal apart from spacing: a version that only moves spaces or line breaks isn't a change."""
    return re.sub(r"\s+", " ", a).strip() == re.sub(r"\s+", " ", b).strip()


def create_version(session: Session, actor: Actor, submission_id: int, copy_text: str, expected_version_no: int) -> int:
    """Save a new version of the copy: lock, check, pre-check, carry over decisions, log, all in
    one transaction. Returns the submission id."""
    submission = lock_visible_submission(session, actor, submission_id, not_found("submission_not_found", "Submission not found."))
    update_check(actor, submission).enforce()
    if expected_version_no != submission.current_version_no:
        raise conflict(
            "stale_version",
            f"It's at v{submission.current_version_no} now, not v{expected_version_no}. Reload to edit the latest.",
        )
    if not copy_text.strip():
        raise unprocessable("copy_blank", "Add the marketing copy to review.")

    previous = session.scalar(
        select(SubmissionVersion).where(
            SubmissionVersion.submission_id == submission.id,
            SubmissionVersion.version_no == submission.current_version_no,
        )
    )
    if _same_copy(copy_text, previous.copy_text):
        raise conflict("identical_copy", "Nothing changed. Edit the copy before saving a new version.")

    version = SubmissionVersion(
        submission_id=submission.id,
        version_no=previous.version_no + 1,
        copy_text=copy_text,
        created_by_id=actor.user_id,
    )
    session.add(version)
    session.flush()

    decided = _decisions_to_carry(
        list(session.scalars(select(Flag).where(Flag.version_id == previous.id, Flag.status != FlagStatus.OPEN))),
        previous.copy_text,
        copy_text,
    )

    findings = run_rules(copy_text, submission.product, submission.channel, is_affiliate=submission.affiliate_id is not None)
    for finding in findings:
        flag = Flag(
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
        old = decided.get((finding.rule_code, finding.start, finding.end))
        if old is not None and old.matched_text == finding.matched_text:
            flag.status, flag.decided_by_id, flag.decided_at = old.status, old.decided_by_id, old.decided_at
            flag.decision_reason, flag.carried_from_flag_id = old.decision_reason, old.id
        session.add(flag)

    # In review: stays in review (#3). Changes requested or approved: back to review (#2); an
    # approval stays recorded on the version it was given for.
    if submission.status is SubmissionStatus.IN_REVIEW:
        event_type = EventType.UPDATED_DURING_REVIEW
    else:
        event_type = EventType.RESUBMITTED
        submission.status = SubmissionStatus.IN_REVIEW
    submission.current_version_no = version.version_no
    session.add(
        ReviewEvent(
            submission_id=submission.id,
            version_id=version.id,
            actor_id=actor.user_id,
            acting_role=actor.role,
            event_type=event_type,
            visibility=Visibility.SHARED,
        )
    )
    session.commit()
    return submission.id


def _decisions_to_carry(decided_flags: list[Flag], old_copy: str, new_copy: str) -> dict[tuple, Flag]:
    """Carry-over (#6): where each decided flag's words ended up in the new copy.

    The old and new copy are compared character by character; a flag's words carry over only if
    they sit inside a stretch of text that didn't change, at the position that stretch moved to.
    So a decision follows its own occurrence (deleting the first "5.99%" never hands its decision
    to the second), and words that changed, even partly, get a fresh flag. Whole-copy flags have
    no position and carry over by rule. Returns {(rule_code, new_start, new_end): old flag}."""
    carried: dict[tuple, Flag] = {}
    positioned = []
    for old in decided_flags:
        if old.start_pos is None:
            carried[(old.rule_code, None, None)] = old
        else:
            positioned.append(old)
    if not positioned:
        return carried  # nothing to align: skip comparing the two copies
    blocks = SequenceMatcher(None, old_copy, new_copy, autojunk=False).get_matching_blocks()
    for old in positioned:
        for a, b, size in blocks:
            if a <= old.start_pos and old.end_pos <= a + size:
                shift = b - a
                carried[(old.rule_code, old.start_pos + shift, old.end_pos + shift)] = old
                break
    return carried


@dataclass(frozen=True)
class Baseline:
    version_no: int
    copy_text: str


def baseline_for(session: Session, actor: Actor, submission: Submission) -> Baseline | None:
    """The version to compare the current one with, when it's older than the current one:
    - a reviewer: the last version they acted on (REVIEW_EVENTS);
    - the submitter's side: the version the last review decision was made on.
    None when there's nothing to compare (first look, or already on the current version)."""
    if actor.role is Role.REVIEWER:
        condition = (ReviewEvent.actor_id == actor.user_id) & ReviewEvent.event_type.in_(REVIEW_EVENTS)
    else:
        condition = ReviewEvent.event_type.in_(DECISION_EVENTS)
    version_no = session.scalar(
        select(func.max(SubmissionVersion.version_no))
        .join(ReviewEvent, ReviewEvent.version_id == SubmissionVersion.id)
        .where(ReviewEvent.submission_id == submission.id, condition)
    )
    if version_no is None or version_no >= submission.current_version_no:
        return None
    copy = next(v.copy_text for v in submission.versions if v.version_no == version_no)
    return Baseline(version_no=version_no, copy_text=copy)


def updated_since_reviewed(actor: Actor) -> ColumnElement[bool]:
    """True for submissions with a newer version than the last one this reviewer acted on
    (REVIEW_EVENTS: a decision, a reopened flag or an internal note). False for submissions they never reviewed, and for every non-reviewer. One expression, so
    the queue's marker, its filter and the counts can't disagree."""
    if actor.role is not Role.REVIEWER:
        return false()
    last_reviewed = (
        select(func.max(SubmissionVersion.version_no))
        .join(ReviewEvent, ReviewEvent.version_id == SubmissionVersion.id)
        .where(
            ReviewEvent.submission_id == Submission.id,
            ReviewEvent.actor_id == actor.user_id,
            ReviewEvent.event_type.in_(REVIEW_EVENTS),
        )
        .correlate(Submission)
        .scalar_subquery()
    )
    return func.coalesce(last_reviewed < Submission.current_version_no, False)
