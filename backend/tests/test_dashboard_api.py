"""What the dashboard needs from the API: the "updated since you reviewed" filter (same query
as the list and counts) and the recurring issues reviewers keep confirming."""

import pytest
from sqlalchemy import select, text

from app.insights import recurring_issues
from app.models import EventType, ReviewEvent, Role, Submission, SubmissionVersion, User, Visibility
from tests.people import PRIYA_EMAIL, SAM_LANDING, alex, as_, maya, priya, sam_lendfinder, sam_ratescout
from tests.test_submissions import new
from tests.test_queue import counts, ids
from tests.test_review import decide_flag, flags_of
from tests.test_versions import V1, new_version


# --- updated since you reviewed ----------------------------------------------------------------


@pytest.fixture
def updated(client, seeded):
    """Maya decided on Priya's v1; Priya then saved v2."""
    decide_flag(client, maya(seeded), flags_of(seeded, PRIYA_EMAIL)[0].id, "accept")
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.")
    return seeded


def test_updated_filter_lists_what_changed_since_you_reviewed(client, updated):
    assert ids(client, maya(updated), updated=True) == [PRIYA_EMAIL]
    assert counts(client, maya(updated), updated=True) == {"needs_review": 1, "waiting": 0, "done": 0}


def test_updated_filter_is_per_reviewer(client, updated):
    # Alex never reviewed it; non-reviewers have no "last reviewed". List and counts agree.
    for who in (alex, priya, sam_lendfinder):
        assert ids(client, who(updated), updated=True) == []
        assert counts(client, who(updated), updated=True) == {"needs_review": 0, "waiting": 0, "done": 0}


def test_updated_clears_once_you_act_on_the_new_version(client, updated):
    v2_flag = flags_of(updated, PRIYA_EMAIL)[0]
    decide_flag(client, maya(updated), v2_flag.id, "dismiss", "Footnote", version=2)
    assert ids(client, maya(updated), updated=True) == []


def test_reopening_a_flag_on_the_new_version_counts_as_reviewing_it(client, updated):
    v2_flag = flags_of(updated, PRIYA_EMAIL)[0]
    assert v2_flag.carried_from_flag_id is not None  # Maya's acceptance carried over to v2
    response = decide_flag(client, maya(updated), v2_flag.id, "reopen", version=2)
    assert response.status_code == 200, response.text
    assert ids(client, maya(updated), updated=True) == []  # she looked at v2


def test_an_internal_note_on_the_new_version_counts_as_reviewing_it(client, updated):
    # Today a note is only written with a submission decision; this pins a note on its own too.
    v2 = updated.scalar(select(SubmissionVersion).where(SubmissionVersion.submission_id == PRIYA_EMAIL, SubmissionVersion.version_no == 2))
    maya_id = updated.scalar(select(User.id).where(User.name == "Maya Chen"))
    updated.add(
        ReviewEvent(submission_id=PRIYA_EMAIL, version_id=v2.id, actor_id=maya_id, acting_role=Role.REVIEWER, event_type=EventType.COMMENT, visibility=Visibility.INTERNAL, note="Checked")
    )
    updated.commit()
    assert ids(client, maya(updated), updated=True) == []


# --- recurring issues --------------------------------------------------------------------------


def issues(client, headers, **params):
    response = client.get("/api/insights/recurring-issues", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, seeded, submission_id, rule_code, decision="accept", version=1):
    flag = next(f for f in flags_of(seeded, submission_id) if f.rule_code == rule_code)
    decide_flag(client, maya(seeded), flag.id, decision, "Fine" if decision == "dismiss" else None, version=version)


def test_counts_confirmed_issues_by_rule_and_partner(client, seeded):
    confirm(client, seeded, SAM_LANDING, "NO_GUARANTEE")
    confirm(client, seeded, SAM_LANDING, "NO_CREDIT_CHECK")
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    confirm(client, seeded, PRIYA_EMAIL, "URGENCY_NO_DATE", decision="dismiss")  # not an issue: not counted

    body = issues(client, maya(seeded))
    assert body["total"] == 3
    assert {r["rule_code"]: r["count"] for r in body["by_rule"]} == {"NO_GUARANTEE": 1, "NO_CREDIT_CHECK": 1, "RATE_NEEDS_APR": 1}
    assert [(p["name"], p["count"]) for p in body["by_partner"]] == [("LendFinder", 2)]


def test_a_carried_over_confirmation_counts_once(client, seeded):
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    new_version(client, priya(seeded), PRIYA_EMAIL, "New first line. " + V1)  # the confirmation carries to v2
    assert issues(client, maya(seeded))["total"] == 1


def test_only_the_chosen_period_counts(client, seeded):
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    seeded.execute(text("UPDATE flag SET decided_at = now() - interval '60 days' WHERE status = 'accepted'"))
    seeded.commit()
    assert issues(client, maya(seeded))["total"] == 0  # default: last 30 days
    assert issues(client, maya(seeded), days=90)["total"] == 1


def test_recurring_issues_are_for_reviewers(client, seeded):
    for who in (priya, sam_lendfinder):
        response = client.get("/api/insights/recurring-issues", headers=who(seeded))
        assert (response.status_code, response.json()["code"]) == (403, "wrong_role")
    assert client.get("/api/insights/recurring-issues").status_code == 401


@pytest.mark.parametrize("days", [0, 366, "month"])
def test_period_must_be_1_to_365_days(client, seeded, days):
    response = client.get("/api/insights/recurring-issues", params={"days": days}, headers=maya(seeded))
    assert (response.status_code, response.json()["code"]) == (422, "invalid_input")


def test_reviewer_role_matters_not_the_person(client, seeded):
    assert client.get("/api/insights/recurring-issues", headers=as_(seeded, "Jordan Lee", Role.MARKETER)).status_code == 403
    assert client.get("/api/insights/recurring-issues", headers=as_(seeded, "Jordan Lee", Role.REVIEWER)).status_code == 200


def test_total_includes_internal_submissions(client, seeded):
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")  # internal: no partner
    body = issues(client, maya(seeded))
    assert (body["total"], body["by_partner"]) == (1, [])
    assert body["by_rule"] == [{"rule_code": "RATE_NEEDS_APR", "title": "Rate shown without APR", "count": 1}]


def test_by_rule_and_by_partner_keep_the_top_ones(client, seeded):
    response = client.post("/api/submissions", json=new(copy_text="Guaranteed approval, no credit check!"), headers=sam_ratescout(seeded))
    assert response.status_code == 201, response.text
    ratescout_post = response.json()["id"]
    confirm(client, seeded, SAM_LANDING, "NO_GUARANTEE")
    confirm(client, seeded, SAM_LANDING, "NO_CREDIT_CHECK")
    confirm(client, seeded, ratescout_post, "NO_GUARANTEE")

    top = recurring_issues(seeded, days=30, limit=1)
    assert top.total == 3  # the limit never changes the total
    assert [(r.rule_code, r.count) for r in top.by_rule] == [("NO_GUARANTEE", 2)]
    assert [(p.name, p.count) for p in top.by_partner] == [("LendFinder", 2)]


def test_reconfirming_a_carried_flag_counts_in_the_new_period(client, seeded):
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    new_version(client, priya(seeded), PRIYA_EMAIL, "New first line. " + V1)  # carried to v2, same date
    seeded.execute(text("UPDATE flag SET decided_at = now() - interval '60 days' WHERE status = 'accepted'"))
    seeded.commit()
    assert issues(client, maya(seeded))["total"] == 0  # confirmed before the period, only carried since

    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", decision="reopen", version=2)
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", version=2)
    assert issues(client, maya(seeded))["total"] == 1
    assert next(f for f in flags_of(seeded, PRIYA_EMAIL) if f.rule_code == "RATE_NEEDS_APR").carried_from_flag_id is not None


def test_an_issue_confirmed_on_two_versions_counts_once(client, seeded):
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    new_version(client, priya(seeded), PRIYA_EMAIL, "New first line. " + V1)
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", decision="reopen", version=2)
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", version=2)
    assert issues(client, maya(seeded))["total"] == 1


def test_reopening_or_dismissing_on_a_later_version_removes_the_confirmation(client, seeded):
    # The latest decision on an issue is what counts: reopened means "not decided", dismissed
    # means "not an issue", even though v1 still records the earlier confirmation.
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    new_version(client, priya(seeded), PRIYA_EMAIL, "New first line. " + V1)
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", decision="reopen", version=2)
    assert issues(client, maya(seeded))["total"] == 0
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR", decision="dismiss", version=2)
    assert issues(client, maya(seeded))["total"] == 0


def test_an_issue_fixed_in_a_later_version_still_counts(client, seeded):
    # Confirmed on v1, gone from v2: exactly the mistake worth coaching on.
    confirm(client, seeded, PRIYA_EMAIL, "RATE_NEEDS_APR")
    response = new_version(client, priya(seeded), PRIYA_EMAIL, V1.replace("5.99%", "5.99% APR"))
    assert response.status_code == 201, response.text
    assert "RATE_NEEDS_APR" not in [f["rule_code"] for f in response.json()["flags"]]  # fixed in v2
    body = issues(client, maya(seeded))
    assert (body["total"], body["by_rule"][0]["rule_code"]) == (1, "RATE_NEEDS_APR")
