"""What the dashboard needs from the API: the "updated since you reviewed" filter (same query
as the list and counts) and the recurring issues reviewers keep confirming."""

import pytest
from sqlalchemy import text

from app.models import Role
from tests.people import PRIYA_EMAIL, SAM_LANDING, alex, as_, maya, priya, sam_lendfinder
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
    assert ids(client, alex(updated), updated=True) == []  # Alex never reviewed it
    assert ids(client, priya(updated), updated=True) == []  # only reviewers have a "last reviewed"


def test_updated_clears_once_you_act_on_the_new_version(client, updated):
    v2_flag = flags_of(updated, PRIYA_EMAIL)[0]
    decide_flag(client, maya(updated), v2_flag.id, "dismiss", "Footnote", version=2)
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
