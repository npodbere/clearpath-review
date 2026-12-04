"""Review decisions: one flag at a time (accept / dismiss / reopen) and the submission (approve /
request changes / reject), with every guard enforced on the server."""

from datetime import timedelta

import app.review

import pytest
from sqlalchemy import func, select

from app.dates import today
from app.models import EventType, Flag, ReviewEvent, Role, Submission, SubmissionStatus, SubmissionVersion, User
from tests.people import JORDAN_POST, PRIYA_EMAIL, SAM_LANDING, alex, as_, maya, priya, sam_lendfinder


def flags_of(session, submission_id: int) -> list[Flag]:
    sub = session.get(Submission, submission_id)
    version = next(v for v in sub.versions if v.version_no == sub.current_version_no)
    return sorted(session.scalars(select(Flag).where(Flag.version_id == version.id)), key=lambda f: f.id)


def decide_flag(client, headers, flag_id, decision, reason=None, version=1):
    return client.post(f"/api/flags/{flag_id}/decision", json={"decision": decision, "reason": reason, "expected_version_no": version}, headers=headers)


def decide(client, headers, submission_id, decision, shared=None, internal=None, version=1):
    body = {"decision": decision, "expected_version_no": version, "shared_note": shared, "internal_note": internal}
    return client.post(f"/api/submissions/{submission_id}/decision", json=body, headers=headers)


def events(session, submission_id, event_type) -> list[ReviewEvent]:
    return list(session.scalars(select(ReviewEvent).where(ReviewEvent.submission_id == submission_id, ReviewEvent.event_type == event_type)))


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


# --- flag decisions --------------------------------------------------------------------------


def test_accepting_a_flag_records_who_and_tells_the_submitter(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    body = decide_flag(client, maya(seeded), flag.id, "accept").json()

    decided = next(f for f in body["flags"] if f["id"] == flag.id)
    assert decided["status"] == "accepted" and decided["decided_by"]["name"] == "Maya Chen"
    [event] = events(seeded, PRIYA_EMAIL, EventType.FLAG_ACCEPTED)
    assert (event.flag_id, event.visibility.value) == (flag.id, "shared")
    submitter_view = client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=priya(seeded)).json()
    assert "flag_accepted" in [e["type"] for e in submitter_view["history"]]


def test_repeating_a_decision_logs_it_once(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    for _ in range(3):
        assert decide_flag(client, maya(seeded), flag.id, "accept").status_code == 200
    assert len(events(seeded, PRIYA_EMAIL, EventType.FLAG_ACCEPTED)) == 1


@pytest.mark.parametrize("reason", [None, "", "   \n"])
def test_dismissing_needs_a_reason(client, seeded, reason):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    assert_error(decide_flag(client, maya(seeded), flag.id, "dismiss", reason), 422, "reason_required")


def test_dismissal_reason_is_internal(client, seeded):
    flag = flags_of(seeded, SAM_LANDING)[2]
    decide_flag(client, maya(seeded), flag.id, "dismiss", "  Legal cleared this wording  ")

    staff = client.get(f"/api/submissions/{SAM_LANDING}", headers=maya(seeded)).json()
    partner = client.get(f"/api/submissions/{SAM_LANDING}", headers=sam_lendfinder(seeded)).json()
    assert next(f for f in staff["flags"] if f["id"] == flag.id)["decision_reason"] == "Legal cleared this wording"
    assert next(f for f in partner["flags"] if f["id"] == flag.id)["decision_reason"] is None
    assert "flag_dismissed" not in [e["type"] for e in partner["history"]]


def test_reopening_clears_the_decision(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    decide_flag(client, maya(seeded), flag.id, "dismiss", "Fine in context")
    body = decide_flag(client, maya(seeded), flag.id, "reopen").json()
    reopened = next(f for f in body["flags"] if f["id"] == flag.id)
    assert (reopened["status"], reopened["decided_by"], reopened["decision_reason"]) == ("open", None, None)
    assert len(events(seeded, PRIYA_EMAIL, EventType.FLAG_REOPENED)) == 1


def test_submitters_cannot_decide_flags(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    assert_error(decide_flag(client, priya(seeded), flag.id, "accept"), 403, "wrong_role")


def test_nobody_decides_flags_on_their_own_work(client, seeded):
    jordan_marketer = as_(seeded, "Jordan Lee", Role.MARKETER)
    copy = {"title": "Jordan's loan email", "product": "personal_loan", "channel": "email", "launch_date": (today() + timedelta(days=3)).isoformat(), "copy_text": "Rates as low as 5.99%."}
    created = client.post("/api/submissions", json=copy, headers=jordan_marketer).json()
    flag_id = created["flags"][0]["id"]
    assert_error(decide_flag(client, as_(seeded, "Jordan Lee", Role.REVIEWER), flag_id, "accept"), 403, "own_work")
    assert decide_flag(client, alex(seeded), flag_id, "accept").status_code == 200


def test_a_flag_you_cannot_see_is_404(client, seeded):
    flag = flags_of(seeded, SAM_LANDING)[0]
    taylor = as_(seeded, "Taylor Brooks", Role.AFFILIATE, "CardCompare")
    assert_error(decide_flag(client, taylor, flag.id, "accept"), 404, "flag_not_found")
    assert_error(decide_flag(client, maya(seeded), 99_999, "accept"), 404, "flag_not_found")


def test_deciding_on_an_outdated_view_is_refused(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    response = decide_flag(client, maya(seeded), flag.id, "accept", version=2)
    assert_error(response, 409, "stale_version")


def test_flags_on_an_older_version_cannot_be_decided(client, seeded):
    old_flag = flags_of(seeded, PRIYA_EMAIL)[0]
    sub = seeded.get(Submission, PRIYA_EMAIL)
    seeded.add(SubmissionVersion(submission_id=sub.id, version_no=2, copy_text="Rates from 5.99% APR.", created_by_id=sub.submitted_by_id))
    sub.current_version_no = 2
    seeded.commit()
    assert_error(decide_flag(client, maya(seeded), old_flag.id, "accept", version=2), 409, "stale_version")


# --- submission decisions --------------------------------------------------------------------


def test_approve_needs_every_flag_dismissed(client, seeded):
    first, second = flags_of(seeded, PRIYA_EMAIL)
    assert_error(decide(client, maya(seeded), PRIYA_EMAIL, "approve"), 409, "flags_open")

    decide_flag(client, maya(seeded), first.id, "accept")
    decide_flag(client, maya(seeded), second.id, "dismiss", "Date is in the footer")
    response = decide(client, maya(seeded), PRIYA_EMAIL, "approve")
    assert_error(response, 409, "flags_accepted")
    assert response.json()["detail"] == "1 confirmed issue needs fixing. Request changes instead."

    decide_flag(client, maya(seeded), first.id, "dismiss", "APR is in the same sentence after all")
    body = decide(client, maya(seeded), PRIYA_EMAIL, "approve", shared="Good to go").json()
    assert body["status"] == "approved"
    [event] = events(seeded, PRIYA_EMAIL, EventType.APPROVED)
    assert (event.note, event.visibility.value) == ("Good to go", "shared")


def test_detail_explains_why_approve_is_blocked_by_accepted_flags(client, seeded):
    for flag in flags_of(seeded, PRIYA_EMAIL):
        decide_flag(client, maya(seeded), flag.id, "accept")
    approve = client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=maya(seeded)).json()["allowed_actions"]["approve"]
    assert approve == {"allowed": False, "reason": "2 confirmed issues need fixing. Request changes instead."}


def test_zero_flags_is_approved_by_a_person(client, seeded):
    assert decide(client, maya(seeded), JORDAN_POST, "approve").json()["status"] == "approved"


def test_request_changes_needs_an_accepted_flag_or_a_note(client, seeded):
    assert_error(decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="  "), 422, "feedback_required")
    assert decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="Add the APR").json()["status"] == "changes_requested"


def test_request_changes_with_an_accepted_flag_needs_no_note(client, seeded):
    decide_flag(client, maya(seeded), flags_of(seeded, PRIYA_EMAIL)[0].id, "accept")
    assert decide(client, maya(seeded), PRIYA_EMAIL, "request_changes").json()["status"] == "changes_requested"


def test_reject_needs_a_reason_and_is_final(client, seeded):
    assert_error(decide(client, maya(seeded), SAM_LANDING, "reject"), 422, "reason_required")
    body = decide(client, maya(seeded), SAM_LANDING, "reject", shared="Guaranteed approval can't be fixed by rewording").json()
    assert body["status"] == "rejected"
    partner = client.get(f"/api/submissions/{SAM_LANDING}", headers=sam_lendfinder(seeded)).json()
    assert partner["allowed_actions"]["update"]["reason"] == "It's final. Start a new submission from this copy instead."
    assert "Guaranteed approval can't be fixed by rewording" in [e["note"] for e in partner["history"]]


def test_internal_note_is_staff_only(client, seeded):
    decide(client, maya(seeded), SAM_LANDING, "reject", shared="Rejected: see the flags", internal="Third time this month")
    staff = client.get(f"/api/submissions/{SAM_LANDING}", headers=maya(seeded)).json()
    partner = client.get(f"/api/submissions/{SAM_LANDING}", headers=sam_lendfinder(seeded)).json()
    assert "Third time this month" in [e["note"] for e in staff["history"]]
    assert "Third time this month" not in [e["note"] for e in partner["history"]]


def test_decisions_only_while_in_review(client, seeded):
    decide(client, maya(seeded), JORDAN_POST, "approve")
    assert_error(decide(client, alex(seeded), JORDAN_POST, "reject", shared="Changed my mind"), 409, "not_in_review")
    decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="Add the APR")
    assert_error(decide_flag(client, maya(seeded), flags_of(seeded, PRIYA_EMAIL)[0].id, "accept"), 409, "not_in_review")


def test_submission_decisions_check_role_own_work_and_version(client, seeded):
    assert_error(decide(client, priya(seeded), PRIYA_EMAIL, "approve"), 403, "wrong_role")
    assert_error(decide(client, as_(seeded, "Jordan Lee", Role.REVIEWER), JORDAN_POST, "approve"), 403, "own_work")
    assert_error(decide(client, maya(seeded), JORDAN_POST, "approve", version=3), 409, "stale_version")
    assert_error(decide(client, sam_lendfinder(seeded), PRIYA_EMAIL, "approve"), 404, "submission_not_found")


def test_a_version_author_cannot_review_even_if_someone_else_submitted_it(client, seeded):
    # Priya submitted it; Jordan wrote version 2. Jordan is out as a reviewer, Alex isn't.
    sub = seeded.get(Submission, PRIYA_EMAIL)
    jordan_user = seeded.scalar(select(User).where(User.name == "Jordan Lee"))
    v2 = SubmissionVersion(submission_id=sub.id, version_no=2, copy_text="Rates from 5.99% APR. Act now!", created_by_id=jordan_user.id)
    seeded.add(v2)
    seeded.flush()
    seeded.add(Flag(version_id=v2.id, source="rule", rule_code="URGENCY_NO_DATE", severity="medium", title="Urgency without an end date", explanation="x", suggested_fix="y", start_pos=22, end_pos=29, matched_text="Act now"))
    sub.current_version_no = 2
    seeded.commit()
    flag_id = flags_of(seeded, PRIYA_EMAIL)[0].id
    jordan_reviewer = as_(seeded, "Jordan Lee", Role.REVIEWER)

    assert_error(decide_flag(client, jordan_reviewer, flag_id, "accept", version=2), 403, "own_work")
    assert_error(decide(client, jordan_reviewer, PRIYA_EMAIL, "request_changes", shared="Fix it", version=2), 403, "own_work")
    assert decide_flag(client, alex(seeded), flag_id, "accept", version=2).status_code == 200
    assert decide(client, alex(seeded), PRIYA_EMAIL, "request_changes", version=2).status_code == 200


def test_a_retried_flag_decision_succeeds_after_the_review_moved_on(client, seeded):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    assert decide_flag(client, maya(seeded), flag.id, "accept").status_code == 200
    assert decide(client, maya(seeded), PRIYA_EMAIL, "request_changes").status_code == 200
    # The first "accept" response was lost; the browser sends it again.
    retry = decide_flag(client, maya(seeded), flag.id, "accept")
    assert retry.status_code == 200
    assert next(f for f in retry.json()["flags"] if f["id"] == flag.id)["status"] == "accepted"
    assert len(events(seeded, PRIYA_EMAIL, EventType.FLAG_ACCEPTED)) == 1
    # Changing the flag now is refused, and the usual checks still apply to a retry.
    assert_error(decide_flag(client, maya(seeded), flag.id, "reopen"), 409, "not_in_review")
    assert_error(decide_flag(client, priya(seeded), flag.id, "accept"), 403, "wrong_role")
    assert_error(decide_flag(client, maya(seeded), flag.id, "accept", version=2), 409, "stale_version")


def test_repeating_a_submission_decision_is_a_no_op(client, seeded):
    first = decide(client, maya(seeded), JORDAN_POST, "approve", shared="Good to go")
    again = decide(client, maya(seeded), JORDAN_POST, "approve", shared="Good to go")
    assert (first.status_code, again.status_code) == (200, 200)
    assert again.json()["status"] == "approved"
    assert len(events(seeded, JORDAN_POST, EventType.APPROVED)) == 1
    # A different decision after it's decided is still refused, and so is an outdated view.
    assert_error(decide(client, maya(seeded), JORDAN_POST, "reject", shared="No"), 409, "not_in_review")
    assert_error(decide(client, maya(seeded), JORDAN_POST, "approve", version=2), 409, "stale_version")
    assert_error(decide(client, as_(seeded, "Jordan Lee", Role.REVIEWER), JORDAN_POST, "approve"), 403, "own_work")


def _fail_audit_writes(monkeypatch):
    def broken(*_, **__):
        raise RuntimeError("audit write failed")

    monkeypatch.setattr(app.review, "_event", broken)


def test_a_flag_decision_that_fails_part_way_saves_nothing(client, seeded, monkeypatch):
    flag = flags_of(seeded, PRIYA_EMAIL)[0]
    before = seeded.scalar(select(func.count()).select_from(ReviewEvent))
    _fail_audit_writes(monkeypatch)
    with pytest.raises(RuntimeError):
        decide_flag(client, maya(seeded), flag.id, "accept")
    seeded.rollback()  # what the request's session does when it closes
    seeded.expire_all()
    restored = seeded.get(Flag, flag.id)
    assert (restored.status.value, restored.decided_by_id, restored.decided_at) == ("open", None, None)
    assert seeded.scalar(select(func.count()).select_from(ReviewEvent)) == before


def test_a_submission_decision_that_fails_part_way_saves_nothing(client, seeded, monkeypatch):
    before = seeded.scalar(select(func.count()).select_from(ReviewEvent))
    _fail_audit_writes(monkeypatch)
    with pytest.raises(RuntimeError):
        decide(client, maya(seeded), JORDAN_POST, "approve")
    seeded.rollback()
    seeded.expire_all()
    assert seeded.get(Submission, JORDAN_POST).status is SubmissionStatus.IN_REVIEW
    assert seeded.scalar(select(func.count()).select_from(ReviewEvent)) == before


def test_a_refused_decision_changes_nothing(client, seeded):
    before = seeded.scalar(select(func.count()).select_from(ReviewEvent))
    decide(client, maya(seeded), PRIYA_EMAIL, "approve")  # refused: flags open
    seeded.expire_all()
    assert seeded.get(Submission, PRIYA_EMAIL).status is SubmissionStatus.IN_REVIEW
    assert seeded.scalar(select(func.count()).select_from(ReviewEvent)) == before


def test_bad_decision_values_are_422(client, seeded):
    assert_error(decide(client, maya(seeded), PRIYA_EMAIL, "publish"), 422, "invalid_input")
    assert_error(decide_flag(client, maya(seeded), flags_of(seeded, PRIYA_EMAIL)[0].id, "maybe"), 422, "invalid_input")
