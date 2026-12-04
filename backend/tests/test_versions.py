"""New versions of the copy: who may save one, how the status moves, what's refused, carrying
decisions over to the same words, and "what changed since you last looked"."""

import pytest
from sqlalchemy import func, select

import app.versions
from app.models import EventType, Flag, ReviewEvent, Role, Submission, SubmissionVersion
from tests.people import JORDAN_POST, PRIYA_EMAIL, SAM_LANDING, alex, as_, maya, priya, sam_lendfinder
from tests.test_review import decide, decide_flag, flags_of

# Priya's seeded email (v1): "Consolidate your debt this spring. Rates as low as 5.99%. Act now!\n
# All loans are subject to credit approval." Flags: 5.99% (rate) and "Act now" (urgency).
V1 = "Consolidate your debt this spring. Rates as low as 5.99%. Act now!\nAll loans are subject to credit approval."


def new_version(client, headers, submission_id, copy, version=1):
    return client.post(f"/api/submissions/{submission_id}/versions", json={"copy_text": copy, "expected_version_no": version}, headers=headers)


def assert_error(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def flag(body, rule):
    return next(f for f in body["flags"] if f["rule_code"] == rule)


def events(session, submission_id, event_type):
    return list(session.scalars(select(ReviewEvent).where(ReviewEvent.submission_id == submission_id, ReviewEvent.event_type == event_type)))


# --- the status ------------------------------------------------------------------------------


def test_resubmitting_after_changes_requested_goes_back_to_review(client, seeded):
    decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="Add the APR")
    response = new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%.", "5.99% APR."))

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["status"], body["current_version"]["version_no"]) == ("in_review", 2)
    assert [f["rule_code"] for f in body["flags"]] == ["URGENCY_NO_DATE"]  # the APR fix cleared the rate flag
    assert [v["version_no"] for v in body["versions"]] == [1, 2]
    assert len(events(seeded, PRIYA_EMAIL, EventType.RESUBMITTED)) == 1


def test_updating_during_review_stays_in_review(client, seeded):
    body = new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.").json()
    assert body["status"] == "in_review"
    assert len(events(seeded, PRIYA_EMAIL, EventType.UPDATED_DURING_REVIEW)) == 1


def test_editing_after_approval_needs_review_again(client, seeded):
    decide(client, maya(seeded), JORDAN_POST, "approve")
    jordan = as_(seeded, "Jordan Lee", Role.MARKETER)
    body = new_version(client, jordan, JORDAN_POST, "Earn 3% cash back on everything. See rates and fees.").json()
    assert body["status"] == "in_review"
    [approval] = events(seeded, JORDAN_POST, EventType.APPROVED)
    assert seeded.get(SubmissionVersion, approval.version_id).version_no == 1  # the approval stays on v1


def test_rejected_is_final(client, seeded):
    decide(client, maya(seeded), SAM_LANDING, "reject", shared="Can't be fixed")
    assert_error(new_version(client, sam_lendfinder(seeded), SAM_LANDING, "Something new."), 409, "final")


# --- refused -----------------------------------------------------------------------------------


@pytest.mark.parametrize("copy", [V1, V1 + "  ", V1.replace("\n", "  "), "  " + V1.replace(" ", "\n", 1)])
def test_the_same_copy_is_not_a_new_version(client, seeded, copy):
    assert_error(new_version(client, priya(seeded), PRIYA_EMAIL, copy), 409, "identical_copy")


@pytest.mark.parametrize("copy", ["", "   \n\t "])
def test_blank_copy_is_refused(client, seeded, copy):
    assert_error(new_version(client, priya(seeded), PRIYA_EMAIL, copy), 422, "copy_blank")


def test_too_long_copy_is_refused(client, seeded):
    assert_error(new_version(client, priya(seeded), PRIYA_EMAIL, "x" * 10_001), 422, "invalid_input")


def test_editing_an_outdated_version_is_refused(client, seeded):
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.")
    assert_error(new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Different.", version=1), 409, "stale_version")


def test_only_the_submitter_in_their_role_can_save_a_version(client, seeded):
    assert_error(new_version(client, maya(seeded), PRIYA_EMAIL, "x"), 403, "wrong_role")
    assert_error(new_version(client, as_(seeded, "Jordan Lee", Role.MARKETER), PRIYA_EMAIL, "x"), 403, "not_submitter")
    assert_error(new_version(client, as_(seeded, "Sam Ortiz", Role.AFFILIATE, "RateScout"), SAM_LANDING, "x"), 404, "submission_not_found")
    assert_error(new_version(client, priya(seeded), SAM_LANDING, "x"), 404, "submission_not_found")


def test_a_failure_part_way_saves_nothing(client, seeded, monkeypatch):
    def broken(*_, **__):
        raise RuntimeError("rule engine crashed")

    monkeypatch.setattr(app.versions, "run_rules", broken)
    with pytest.raises(RuntimeError):
        new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " New.")
    seeded.rollback()
    seeded.expire_all()
    assert seeded.get(Submission, PRIYA_EMAIL).current_version_no == 1
    assert seeded.scalar(select(func.count()).select_from(SubmissionVersion).where(SubmissionVersion.submission_id == PRIYA_EMAIL)) == 1


# --- carry-over (#6) -----------------------------------------------------------------------------


def test_decisions_on_unchanged_words_carry_over(client, seeded):
    rate, urgency = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "dismiss", "APR is in the footer")
    decide_flag(client, maya(seeded), urgency.id, "accept")

    body = new_version(client, priya(seeded), PRIYA_EMAIL, "New opening line. " + V1).json()

    carried_rate, carried_urgency = flag(body, "RATE_NEEDS_APR"), flag(body, "URGENCY_NO_DATE")
    assert (carried_rate["status"], carried_rate["decision_reason"], carried_rate["carried_over"]) == ("dismissed", "APR is in the footer", True)
    assert (carried_urgency["status"], carried_urgency["decided_by"]["name"], carried_urgency["carried_over"]) == ("accepted", "Maya Chen", True)
    # Positions moved with the new first line; the highlight still points at the same words.
    copy = body["current_version"]["copy_text"]
    assert copy[carried_rate["start"] : carried_rate["end"]] == "5.99%"
    # The confirmed issue still blocks approval: it wasn't fixed.
    assert client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=maya(seeded)).json()["allowed_actions"]["approve"]["allowed"] is False


def test_approval_on_a_new_version_needs_every_flag_dismissed(client, seeded):
    rate, urgency = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), urgency.id, "accept")
    # v2 adds a new rate flag (open) and keeps the accepted urgency flag (carried).
    body = new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%", "4.99%")).json()

    open_refusal = decide(client, maya(seeded), PRIYA_EMAIL, "approve", version=2)
    assert_error(open_refusal, 409, "flags_open")
    decide_flag(client, maya(seeded), flag(body, "RATE_NEEDS_APR")["id"], "dismiss", "Footnoted", version=2)
    accepted_refusal = decide(client, maya(seeded), PRIYA_EMAIL, "approve", version=2)
    assert_error(accepted_refusal, 409, "flags_accepted")
    assert events(seeded, PRIYA_EMAIL, EventType.APPROVED) == []


def test_changed_words_get_a_fresh_flag(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "dismiss", "Fine")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%", "4.99%")).json()
    fresh = flag(body, "RATE_NEEDS_APR")
    assert (fresh["matched_text"], fresh["status"], fresh["carried_over"]) == ("4.99%", "open", False)


def test_open_flags_stay_open(client, seeded):
    body = new_version(client, priya(seeded), PRIYA_EMAIL, "New opening line. " + V1).json()
    assert {f["status"] for f in body["flags"]} == {"open"}
    assert not any(f["carried_over"] for f in body["flags"])


def test_whole_copy_decisions_carry_over_by_rule(client, seeded):
    sam = sam_lendfinder(seeded)
    disclosure = next(f for f in flags_of(seeded, SAM_LANDING) if f.rule_code == "AFFILIATE_DISCLOSURE")
    decide_flag(client, maya(seeded), disclosure.id, "accept")
    copy = seeded.get(Submission, SAM_LANDING).versions[0].copy_text
    body = new_version(client, sam, SAM_LANDING, copy + " Apply today.").json()
    assert flag(body, "AFFILIATE_DISCLOSURE")["status"] == "accepted"


TWO = "Rates as low as 5.99%. Or 5.99% for members.\nAll loans are subject to credit approval."


def _two_rates(client, seeded, decide_which: str):
    """Version 2 has "5.99%" twice; the `decide_which` one ("first" or "second") gets dismissed."""
    new_version(client, priya(seeded), PRIYA_EMAIL, TWO)
    first, second = sorted((f for f in flags_of(seeded, PRIYA_EMAIL) if f.rule_code == "RATE_NEEDS_APR"), key=lambda f: f.start_pos)
    decide_flag(client, maya(seeded), (first if decide_which == "first" else second).id, "dismiss", "Footnoted", version=2)


def rate_statuses(body) -> list[str]:
    """Status of each rate flag, in reading order."""
    return [f["status"] for f in sorted(body["flags"], key=lambda f: f["start"] or 0) if f["rule_code"] == "RATE_NEEDS_APR"]


def test_repeated_words_carry_one_decision_each(client, seeded):
    _two_rates(client, seeded, "first")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, TWO + " Thanks!", version=2).json()
    assert rate_statuses(body) == ["dismissed", "open"]


def test_a_decision_follows_its_own_occurrence_when_an_earlier_one_is_open(client, seeded):
    _two_rates(client, seeded, "second")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, TWO + " Thanks!", version=2).json()
    assert rate_statuses(body) == ["open", "dismissed"]


def test_deleting_the_decided_occurrence_does_not_pass_its_decision_on(client, seeded):
    _two_rates(client, seeded, "first")
    # The first "5.99%" (dismissed) is deleted; the remaining one was open and stays open.
    body = new_version(client, priya(seeded), PRIYA_EMAIL, TWO.replace("Rates as low as 5.99%. ", ""), version=2).json()
    assert rate_statuses(body) == ["open"]


def test_partly_changed_words_get_a_fresh_flag(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "dismiss", "Fine")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%", "15.99%")).json()
    assert flag(body, "RATE_NEEDS_APR")["status"] == "open"


def test_a_carried_decision_can_be_reopened(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "dismiss", "Fine")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, "New opening line. " + V1).json()
    carried = flag(body, "RATE_NEEDS_APR")
    reopened = decide_flag(client, alex(seeded), carried["id"], "reopen", version=2).json()
    assert flag(reopened, "RATE_NEEDS_APR")["status"] == "open"


def test_new_flags_pass_the_database_highlight_check(client, seeded):
    # The trigger checks every highlight against the version's copy; a 201 means it accepted all.
    assert new_version(client, priya(seeded), PRIYA_EMAIL, "Café ☕ deal: 5.99%! Act now.\nAll loans are subject to credit approval.").status_code == 201
    assert seeded.scalar(select(func.count()).select_from(Flag).join(SubmissionVersion).where(SubmissionVersion.version_no == 2)) >= 2


# --- what changed since you last looked --------------------------------------------------------


def test_reviewers_compare_with_the_version_they_last_decided_on(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "accept")
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.")

    maya_view = client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=maya(seeded)).json()
    assert maya_view["baseline"] == {"version_no": 1, "copy_text": V1}
    # Alex hasn't looked at it yet: nothing to compare with.
    assert client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=alex(seeded)).json()["baseline"] is None


def test_no_baseline_once_you_have_acted_on_the_current_version(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "accept")
    body = new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.").json()
    decide_flag(client, maya(seeded), flag(body, "URGENCY_NO_DATE")["id"], "accept", version=2)
    assert client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=maya(seeded)).json()["baseline"] is None


def test_submitters_compare_with_the_version_the_change_request_was_on(client, seeded):
    decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="Add the APR")
    new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%.", "5.99% APR."))
    assert client.get(f"/api/submissions/{PRIYA_EMAIL}", headers=priya(seeded)).json()["baseline"]["version_no"] == 1


def test_queue_marks_what_was_updated_since_you_reviewed(client, seeded):
    rate, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), rate.id, "accept")

    def marker(headers):
        return {r["id"]: r["updated_since_you_reviewed"] for r in client.get("/api/submissions", headers=headers).json()}[PRIYA_EMAIL]

    assert marker(maya(seeded)) is False  # nothing new yet
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.")
    assert marker(maya(seeded)) is True
    assert marker(alex(seeded)) is False  # never reviewed it
    assert next(r for r in client.get("/api/submissions", headers=priya(seeded)).json() if r["id"] == PRIYA_EMAIL)["updated_since_you_reviewed"] is False


def test_copies_are_compared_only_when_a_positioned_decision_needs_it(client, seeded, monkeypatch):
    calls = []
    real = app.versions.SequenceMatcher

    def spy(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(app.versions, "SequenceMatcher", spy)
    # No decisions yet: nothing to align.
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " One.")
    assert calls == []
    # A whole-copy decision carries by rule: still nothing to align.
    disclosure = next(f for f in flags_of(seeded, SAM_LANDING) if f.rule_code == "AFFILIATE_DISCLOSURE")
    decide_flag(client, maya(seeded), disclosure.id, "accept")
    copy = seeded.get(Submission, SAM_LANDING).versions[0].copy_text
    assert flag(new_version(client, sam_lendfinder(seeded), SAM_LANDING, copy + " Apply today.").json(), "AFFILIATE_DISCLOSURE")["status"] == "accepted"
    assert calls == []
    # A decision on specific words needs the comparison.
    rate = next(f for f in flags_of(seeded, PRIYA_EMAIL) if f.rule_code == "RATE_NEEDS_APR")
    decide_flag(client, maya(seeded), rate.id, "dismiss", "Fine", version=2)
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Two.", version=2)
    assert calls == [1]
