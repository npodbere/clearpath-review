"""Submissions: creating one (with the pre-check, all or nothing), who sees what, and the
allowed actions the screens display."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select, text

from app.dates import today
from app.models import (
    EventType,
    Flag,
    FlagStatus,
    Membership,
    ReviewEvent,
    Role,
    Submission,
    SubmissionStatus,
    User,
    Visibility,
)
from tests.people import JORDAN_POST, PRIYA_EMAIL, SAM_LANDING, as_, maya, priya, sam_lendfinder, sam_ratescout

def new(**overrides) -> dict:
    body = {
        "title": "Summer loan email",
        "product": "personal_loan",
        "channel": "email",
        "launch_date": (today() + timedelta(days=5)).isoformat(),
        "copy_text": "Rates as low as 5.99%. All loans are subject to credit approval.",
    }
    body.update(overrides)
    return body


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


# --- creating --------------------------------------------------------------------------------


def test_marketer_submits_and_gets_the_pre_check_back(client, seeded):
    response = client.post("/api/submissions", json=new(), headers=priya(seeded))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "in_review"
    assert body["affiliate"] is None
    assert body["submitted_by"]["name"] == "Priya Shah"
    assert body["current_version"]["version_no"] == 1
    assert [(f["rule_code"], f["matched_text"]) for f in body["flags"]] == [("RATE_NEEDS_APR", "5.99%")]
    assert [e["type"] for e in body["history"]] == ["submitted"]
    # The submitter sees the flags right away, and what they can and can't do.
    assert body["allowed_actions"]["update"] == {"allowed": True, "reason": None}
    assert body["allowed_actions"]["approve"] == {"allowed": False, "reason": "Only compliance reviewers can review."}


def test_affiliate_submission_belongs_to_the_partner_of_the_role_used(client, seeded):
    # A partner id in the body is ignored: it comes from the membership.
    other_partner = seeded.scalar(select(Membership.affiliate_id).where(Membership.affiliate_id.is_not(None)).order_by(Membership.affiliate_id.desc()).limit(1))
    response = client.post("/api/submissions", json=new(affiliate_id=other_partner), headers=sam_ratescout(seeded))

    body = response.json()
    assert body["affiliate"]["name"] == "RateScout"
    assert "AFFILIATE_DISCLOSURE" in [f["rule_code"] for f in body["flags"]]
    assert body["flags"][0]["start"] is None  # whole-copy findings come first


def test_reviewers_cannot_submit(client, seeded):
    response = client.post("/api/submissions", json=new(), headers=maya(seeded))
    assert response.status_code == 403
    assert response.json()["code"] == "wrong_role"


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"title": "   "}, "title_blank"),
        ({"copy_text": " \n\t "}, "copy_blank"),
        ({"launch_date": (today() - timedelta(days=1)).isoformat()}, "launch_date_past"),
        ({"title": "x" * 201}, "invalid_input"),
        ({"copy_text": "x" * 10_001}, "invalid_input"),
        ({"product": "crypto"}, "invalid_input"),
        ({"launch_date": "next week"}, "invalid_input"),
    ],
)
def test_bad_input_is_422_with_a_readable_reason(client, seeded, overrides, code):
    response = client.post("/api/submissions", json=new(**overrides), headers=priya(seeded))
    assert response.status_code == 422, response.text
    assert response.json()["code"] == code
    assert isinstance(response.json()["detail"], str)
    assert count(seeded, Submission) == 3


def test_validation_errors_name_the_field(client, seeded):
    body = client.post("/api/submissions", json=new(title="x" * 201), headers=priya(seeded)).json()
    assert body["errors"][0]["field"] == "title"
    assert body["detail"].startswith("title: ")


def test_launch_today_is_allowed(client, seeded):
    assert client.post("/api/submissions", json=new(launch_date=today().isoformat()), headers=priya(seeded)).status_code == 201


def test_title_is_trimmed_but_copy_is_kept_exactly(client, seeded):
    copy = "  Rates as low as 5.99%.\n\nAll loans are subject to credit approval.  "
    body = client.post("/api/submissions", json=new(title="  Spaced  ", copy_text=copy), headers=priya(seeded)).json()
    assert body["title"] == "Spaced"
    assert body["current_version"]["copy_text"] == copy  # highlights point into this exact text
    flag = body["flags"][0]
    assert copy[flag["start"] : flag["end"]] == flag["matched_text"]


def test_a_failure_part_way_saves_nothing(client, seeded, monkeypatch):
    def broken(*_, **__):
        raise RuntimeError("rule engine crashed")

    monkeypatch.setattr("app.submissions.run_rules", broken)
    with pytest.raises(RuntimeError):
        client.post("/api/submissions", json=new(), headers=priya(seeded))
    seeded.rollback()  # what the real request session does when it closes
    assert count(seeded, Submission) == 3
    assert count(seeded, ReviewEvent) == 3


def test_start_again_from_a_rejected_submission(client, seeded):
    seeded.get(Submission, PRIYA_EMAIL).status = SubmissionStatus.REJECTED
    seeded.commit()
    response = client.post("/api/submissions", json=new(based_on_submission_id=PRIYA_EMAIL), headers=priya(seeded))
    assert response.status_code == 201
    assert response.json()["based_on_submission_id"] == PRIYA_EMAIL


def test_start_again_needs_a_rejected_submission(client, seeded):
    response = client.post("/api/submissions", json=new(based_on_submission_id=PRIYA_EMAIL), headers=priya(seeded))
    assert response.status_code == 409
    assert response.json()["code"] == "not_rejected"


def test_start_again_is_an_allowed_action_once_rejected(client, seeded):
    assert actions(client, priya(seeded), PRIYA_EMAIL)["start_again"] == {
        "allowed": False,
        "reason": "Only a rejected submission can be started again from its copy.",
    }
    seeded.get(Submission, PRIYA_EMAIL).status = SubmissionStatus.REJECTED
    seeded.commit()
    assert actions(client, priya(seeded), PRIYA_EMAIL)["start_again"]["allowed"] is True
    assert actions(client, maya(seeded), PRIYA_EMAIL)["start_again"] == {"allowed": False, "reason": "Reviewers don't submit marketing."}


def test_start_again_from_a_submission_you_cant_see_is_404(client, seeded):
    response = client.post("/api/submissions", json=new(based_on_submission_id=SAM_LANDING), headers=priya(seeded))
    assert response.status_code == 404


def test_start_again_from_another_partners_rejected_submission_is_404(client, seeded):
    # Rejected, so only the partner boundary stops it: same person, other partner's role.
    seeded.get(Submission, SAM_LANDING).status = SubmissionStatus.REJECTED
    seeded.commit()
    response = client.post("/api/submissions", json=new(based_on_submission_id=SAM_LANDING), headers=sam_ratescout(seeded))
    assert (response.status_code, response.json()["code"]) == (404, "submission_not_found")
    assert count(seeded, Submission) == 3


# --- who sees what ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("who", "expected"),
    [
        (maya, [SAM_LANDING, PRIYA_EMAIL, JORDAN_POST]),  # reviewers: everything, soonest launch first
        (priya, [PRIYA_EMAIL, JORDAN_POST]),  # marketers: internal work only
        (sam_lendfinder, [SAM_LANDING]),  # affiliates: their partner only
        (sam_ratescout, []),  # same person, other partner: nothing
    ],
)
def test_list_shows_only_what_the_role_may_see(client, seeded, who, expected):
    assert [s["id"] for s in client.get("/api/submissions", headers=who(seeded)).json()] == expected


@pytest.mark.parametrize(
    ("who", "submission_id"),
    [(sam_ratescout, SAM_LANDING), (sam_lendfinder, PRIYA_EMAIL), (priya, SAM_LANDING), (maya, 999)],
)
def test_detail_you_may_not_see_is_the_same_404_as_missing(client, seeded, who, submission_id):
    response = client.get(f"/api/submissions/{submission_id}", headers=who(seeded))
    assert response.status_code == 404
    assert response.json()["code"] == "submission_not_found"


def test_list_counts_open_flags_on_the_current_version(client, seeded):
    rows = {s["id"]: s for s in client.get("/api/submissions", headers=maya(seeded)).json()}
    assert (rows[PRIYA_EMAIL]["open_flags"], rows[PRIYA_EMAIL]["total_flags"]) == (2, 2)
    assert (rows[JORDAN_POST]["open_flags"], rows[JORDAN_POST]["total_flags"]) == (0, 0)
    assert rows[SAM_LANDING]["affiliate"]["name"] == "LendFinder"


def test_overdue_means_launch_date_passed_while_still_in_progress(client, seeded):
    seeded.execute(text("UPDATE submission SET launch_date = current_date - 3 WHERE id IN (:a, :b)"), {"a": PRIYA_EMAIL, "b": JORDAN_POST})
    seeded.get(Submission, JORDAN_POST).status = SubmissionStatus.APPROVED
    seeded.commit()
    rows = {s["id"]: s["overdue"] for s in client.get("/api/submissions", headers=maya(seeded)).json()}
    assert rows == {PRIYA_EMAIL: True, JORDAN_POST: False, SAM_LANDING: False}


def test_affiliates_dont_see_internal_notes_or_dismissal_reasons(client, seeded):
    sub = seeded.get(Submission, SAM_LANDING)
    reviewer = seeded.scalar(select(User).where(User.name == "Maya Chen"))
    flag = seeded.scalars(select(Flag).where(Flag.version_id == sub.versions[0].id, Flag.start_pos.is_not(None))).first()
    flag.status, flag.decided_by_id, flag.decided_at, flag.decision_reason = FlagStatus.DISMISSED, reviewer.id, func.now(), "Legal approved this wording"
    seeded.add(ReviewEvent(submission_id=sub.id, actor_id=reviewer.id, acting_role=Role.REVIEWER, event_type=EventType.COMMENT, note="Partner keeps doing this", visibility=Visibility.INTERNAL))
    seeded.commit()

    staff = client.get(f"/api/submissions/{SAM_LANDING}", headers=maya(seeded)).json()
    partner = client.get(f"/api/submissions/{SAM_LANDING}", headers=sam_lendfinder(seeded)).json()

    def reason(body):
        return next(f["decision_reason"] for f in body["flags"] if f["id"] == flag.id)

    assert reason(staff) == "Legal approved this wording"
    assert reason(partner) is None
    assert next(f["status"] for f in partner["flags"] if f["id"] == flag.id) == "dismissed"
    assert "Partner keeps doing this" in [e["note"] for e in staff["history"]]
    assert [e["type"] for e in partner["history"]] == ["submitted"]


# --- allowed actions -------------------------------------------------------------------------


def actions(client, headers, submission_id) -> dict:
    return client.get(f"/api/submissions/{submission_id}", headers=headers).json()["allowed_actions"]


def test_reviewer_can_review_but_not_approve_with_open_flags(client, seeded):
    a = actions(client, maya(seeded), PRIYA_EMAIL)
    assert a["decide_flags"]["allowed"] and a["request_changes"]["allowed"] and a["reject"]["allowed"]
    assert a["approve"] == {"allowed": False, "reason": "2 flags still open."}
    assert a["update"] == {"allowed": False, "reason": "Reviewers don't edit submissions."}


def test_zero_flags_still_needs_a_person_to_approve(client, seeded):
    detail = client.get(f"/api/submissions/{JORDAN_POST}", headers=maya(seeded)).json()
    assert detail["flags"] == [] and detail["status"] == "in_review"
    assert detail["allowed_actions"]["approve"]["allowed"] is True


def test_nobody_reviews_their_own_work_even_in_their_reviewer_role(client, seeded):
    a = actions(client, as_(seeded, "Jordan Lee", Role.REVIEWER), JORDAN_POST)
    assert a["approve"] == {"allowed": False, "reason": "You can't review your own work."}
    assert a["decide_flags"]["allowed"] is False


def test_only_the_submitter_can_update(client, seeded):
    assert actions(client, priya(seeded), JORDAN_POST)["update"] == {"allowed": False, "reason": "Only the person who submitted it can update it."}
    assert actions(client, sam_lendfinder(seeded), SAM_LANDING)["update"]["allowed"] is True


def test_final_statuses_cant_be_updated_or_reviewed(client, seeded):
    seeded.get(Submission, PRIYA_EMAIL).status = SubmissionStatus.REJECTED
    seeded.commit()
    assert actions(client, priya(seeded), PRIYA_EMAIL)["update"]["reason"] == "It's final. Start a new submission from this copy instead."
    assert actions(client, maya(seeded), PRIYA_EMAIL)["approve"]["reason"] == "It's rejected, not in review."


def test_list_and_detail_need_a_session(client, seeded):
    assert client.get("/api/submissions").status_code == 401
    assert client.get(f"/api/submissions/{PRIYA_EMAIL}").status_code == 401
