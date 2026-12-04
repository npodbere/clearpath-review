"""Who may see and do what with a submission. The one place these rules live: endpoints enforce
them, and the detail response sends the same answers (with reasons) for the screens to display.

- Reviewers see everything. Marketers see internal submissions (not affiliates'). An affiliate
  sees only their partner's submissions; anything else is "not found", so ids can't be probed.
- Nobody reviews their own work: anyone who wrote any version is out, compared by person, so
  Jordan can't approve his own submission by switching to his reviewer role.
- Affiliates don't see internal notes or the reasons a reviewer dismissed a flag.
"""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, false, true

from app.auth import Actor
from app.models import FlagStatus, Role, Submission, SubmissionStatus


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


YES = Allowed(True)


def _review_check(actor: Actor, submission: Submission) -> Allowed:
    if not actor.is_reviewer:
        return Allowed(False, "Only compliance reviewers can review.")
    if actor.user_id in authors(submission):
        return Allowed(False, "You can't review your own work.")
    if submission.status is not SubmissionStatus.IN_REVIEW:
        return Allowed(False, f"It's {submission.status.value.replace('_', ' ')}, not in review.")
    return YES


def _update_check(actor: Actor, submission: Submission) -> Allowed:
    if actor.is_reviewer:
        return Allowed(False, "Reviewers don't edit submissions.")
    if actor.user_id != submission.submitted_by_id:
        return Allowed(False, "Only the person who submitted it can update it.")
    if submission.affiliate_id != actor.affiliate_id:
        return Allowed(False, "Switch to the role you submitted it with.")
    if submission.status in (SubmissionStatus.REJECTED, SubmissionStatus.WITHDRAWN):
        return Allowed(False, "It's final. Start a new submission from this copy instead.")
    return YES


def allowed_actions(actor: Actor, submission: Submission, open_flags: int) -> dict[str, Allowed]:
    """What this actor may do now, each with the reason when they can't."""
    review = _review_check(actor, submission)
    if review.allowed and open_flags:
        approve = Allowed(False, f"{open_flags} flag{'s' if open_flags != 1 else ''} still open.")
    else:
        approve = review
    return {
        "decide_flags": review,
        "approve": approve,
        "request_changes": review,
        "reject": review,
        "update": _update_check(actor, submission),
    }


def count_open(flags) -> int:
    return sum(1 for f in flags if f.status is FlagStatus.OPEN)
