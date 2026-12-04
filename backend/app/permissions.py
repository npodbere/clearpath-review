"""Who may see and do what with a submission. The one place these rules live: endpoints enforce
them, and the detail response sends the same answers (with reasons) for the screens to display.

- Reviewers see everything. Marketers see internal submissions (not affiliates'). An affiliate
  sees only their partner's submissions; anything else is "not found", so ids can't be probed.
- Nobody reviews their own work: anyone who wrote any version is out, compared by person, so
  Jordan can't approve his own submission by switching to his reviewer role.
- Affiliates don't see internal notes or the reasons a reviewer dismissed a flag.
- Approval needs every flag on the current version dismissed: open flags still need a decision,
  and an accepted flag is a confirmed problem, so the reviewer requests changes instead.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import ColumnElement, false, true

from app.auth import Actor
from app.errors import ApiError
from app.models import Flag, FlagStatus, Role, Submission, SubmissionStatus


def visible_submissions(actor: Actor) -> ColumnElement[bool]:
    """A WHERE clause limiting submissions to what this actor may see."""
    if actor.role is Role.REVIEWER:
        return true()
    if actor.role is Role.MARKETER:
        return Submission.affiliate_id.is_(None)
    if actor.affiliate_id is not None:
        return Submission.affiliate_id == actor.affiliate_id
    return false()


def can_see(actor: Actor, submission: Submission) -> bool:
    if actor.role is Role.REVIEWER:
        return True
    if actor.role is Role.MARKETER:
        return submission.affiliate_id is None
    return actor.affiliate_id is not None and submission.affiliate_id == actor.affiliate_id


def sees_internal(actor: Actor) -> bool:
    """Internal notes and dismissal reasons: ClearPath staff only."""
    return not actor.is_affiliate


def authors(submission: Submission) -> set[int]:
    return {submission.submitted_by_id} | {v.created_by_id for v in submission.versions}


@dataclass(frozen=True)
class Allowed:
    allowed: bool
    reason: str | None = None
    # When an endpoint enforces a "no": the error code and HTTP status to answer with.
    code: str | None = None
    status: int = 403

    def enforce(self) -> None:
        if not self.allowed:
            raise ApiError(self.status, self.code or "not_allowed", self.reason or "Not allowed.")


YES = Allowed(True)


def reviewer_check(actor: Actor, submission: Submission) -> Allowed:
    """Is this actor a reviewer who may review this submission at all (whatever its status)?"""
    if not actor.is_reviewer:
        return Allowed(False, "Only compliance reviewers can review.", "wrong_role")
    if actor.user_id in authors(submission):
        return Allowed(False, "You can't review your own work.", "own_work")
    return YES


def review_check(actor: Actor, submission: Submission) -> Allowed:
    """May this actor decide flags and the submission right now?"""
    reviewer = reviewer_check(actor, submission)
    if not reviewer.allowed:
        return reviewer
    if submission.status is not SubmissionStatus.IN_REVIEW:
        return Allowed(False, f"It's {submission.status.value.replace('_', ' ')}, not in review.", "not_in_review", 409)
    return YES


def approve_check(actor: Actor, submission: Submission, flags: Iterable[Flag]) -> Allowed:
    """Approval needs every flag dismissed: an accepted flag is a confirmed problem to fix."""
    review = review_check(actor, submission)
    if not review.allowed:
        return review
    statuses = [f.status for f in flags]
    open_count = statuses.count(FlagStatus.OPEN)
    accepted = statuses.count(FlagStatus.ACCEPTED)
    if open_count:
        return Allowed(False, f"{_n(open_count, 'flag')} still open.", "flags_open", 409)
    if accepted:
        verb = "needs" if accepted == 1 else "need"
        return Allowed(False, f"{_n(accepted, 'confirmed issue')} {verb} fixing. Request changes instead.", "flags_accepted", 409)
    return YES


def update_check(actor: Actor, submission: Submission) -> Allowed:
    if actor.is_reviewer:
        return Allowed(False, "Reviewers don't edit submissions.", "wrong_role")
    if actor.user_id != submission.submitted_by_id:
        return Allowed(False, "Only the person who submitted it can update it.", "not_submitter")
    if submission.affiliate_id != actor.affiliate_id:
        return Allowed(False, "Switch to the role you submitted it with.", "wrong_role")
    if submission.status in (SubmissionStatus.REJECTED, SubmissionStatus.WITHDRAWN):
        return Allowed(False, "It's final. Start a new submission from this copy instead.", "final", 409)
    return YES


def start_again_check(actor: Actor, submission: Submission) -> Allowed:
    """Start a new submission from this one's copy: only once it's rejected (final). Anyone on the
    submitting side who can see it may; the new submission is theirs."""
    if actor.is_reviewer:
        return Allowed(False, "Reviewers don't submit marketing.", "wrong_role")
    if submission.status is not SubmissionStatus.REJECTED:
        return Allowed(False, "Only a rejected submission can be started again from its copy.", "not_rejected", 409)
    return YES


def allowed_actions(actor: Actor, submission: Submission, flags: Iterable[Flag]) -> dict[str, Allowed]:
    """What this actor may do now, each with the reason when they can't."""
    review = review_check(actor, submission)
    return {
        "decide_flags": review,
        "approve": approve_check(actor, submission, flags),
        "request_changes": review,
        "reject": review,
        "update": update_check(actor, submission),
        "start_again": start_again_check(actor, submission),
    }


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'s' if count != 1 else ''}"
