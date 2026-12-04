"""Review decisions. Both endpoints answer with the updated submission detail, so the screen
shows the new state (and the new allowed actions) without a second request."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import Actor, get_actor
from app.db import get_session
from app.review import MAX_NOTE, FlagDecision, SubmissionDecision, decide_flag, decide_submission
from app.routes.submissions import SubmissionDetail, build_detail
from app.submissions import get_visible_submission

router = APIRouter(prefix="/api", tags=["review"])


class FlagDecisionIn(BaseModel):
    decision: FlagDecision
    reason: str | None = Field(default=None, max_length=MAX_NOTE)  # required to dismiss
    expected_version_no: int  # the version the reviewer is looking at


class SubmissionDecisionIn(BaseModel):
    decision: SubmissionDecision
    expected_version_no: int
    shared_note: str | None = Field(default=None, max_length=MAX_NOTE)  # the submitter sees it
    internal_note: str | None = Field(default=None, max_length=MAX_NOTE)  # compliance staff only


@router.post("/flags/{flag_id}/decision", response_model=SubmissionDetail)
def flag_decision(
    flag_id: int, body: FlagDecisionIn, actor: Actor = Depends(get_actor), session: Session = Depends(get_session)
) -> SubmissionDetail:
    """Accept, dismiss (with a reason) or reopen one flag. One call per flag: the screen autosaves."""
    submission_id = decide_flag(session, actor, flag_id, body.decision, body.reason, body.expected_version_no)
    return build_detail(session, actor, get_visible_submission(session, actor, submission_id))


@router.post("/submissions/{submission_id}/decision", response_model=SubmissionDetail)
def submission_decision(
    submission_id: int, body: SubmissionDecisionIn, actor: Actor = Depends(get_actor), session: Session = Depends(get_session)
) -> SubmissionDetail:
    """Approve (every flag dismissed), request changes (an accepted flag or a note) or reject (a note)."""
    decide_submission(session, actor, submission_id, body.decision, body.expected_version_no, body.shared_note, body.internal_note)
    return build_detail(session, actor, get_visible_submission(session, actor, submission_id))
