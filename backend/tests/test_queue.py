"""Filtering the submission list: tabs, launch dates, product, channel, partner and "mine",
always within what the role may see. Tab counts use the same query as the list."""

from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.dates import today
from app.models import Affiliate, Role, Submission, SubmissionVersion, User
from tests.people import JORDAN_POST, PRIYA_EMAIL, SAM_LANDING, as_, maya, priya, sam_lendfinder
from tests.test_review import decide, decide_flag, flags_of


def ids(client, headers, **params) -> list[int]:
    response = client.get("/api/submissions", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()]


def counts(client, headers, **params) -> dict:
    return client.get("/api/submissions/counts", params=params, headers=headers).json()


def set_launch(session, submission_id: int, days_from_today: int):
    session.execute(text("UPDATE submission SET launch_date = :d WHERE id = :id"), {"d": today() + timedelta(days=days_from_today), "id": submission_id})
    session.commit()


@pytest.fixture
def mixed(client, seeded):
    """Jordan's post approved (done), Priya's email waiting on changes, Sam's page in review."""
    decide(client, maya(seeded), JORDAN_POST, "approve")
    decide(client, maya(seeded), PRIYA_EMAIL, "request_changes", shared="Add the APR")
    return seeded


def test_tabs_split_by_status(client, mixed):
    assert ids(client, maya(mixed), tab="needs_review") == [SAM_LANDING]
    assert ids(client, maya(mixed), tab="waiting") == [PRIYA_EMAIL]
    assert ids(client, maya(mixed), tab="done") == [JORDAN_POST]
    assert counts(client, maya(mixed)) == {"needs_review": 1, "waiting": 1, "done": 1}


def test_counts_always_match_the_list(client, mixed):
    for who in (maya, priya, sam_lendfinder):
        for params in ({}, {"product": "personal_loan"}, {"channel": "email"}, {"due": "this_week"}):
            tabs = counts(client, who(mixed), **params)
            for tab, n in tabs.items():
                assert len(ids(client, who(mixed), tab=tab, **params)) == n, (who.__name__, params, tab)


def test_counts_stay_within_what_the_role_may_see(client, mixed):
    assert counts(client, sam_lendfinder(mixed)) == {"needs_review": 1, "waiting": 0, "done": 0}
    assert counts(client, as_(mixed, "Taylor Brooks", Role.AFFILIATE, "CardCompare")) == {"needs_review": 0, "waiting": 0, "done": 0}


def test_an_affiliate_cannot_filter_their_way_into_another_partner(client, seeded):
    """Sam acting for LendFinder asks for RateScout's work: nothing, on both endpoints."""
    lendfinder, ratescout = (seeded.scalar(select(Affiliate.id).where(Affiliate.name == n)) for n in ("LendFinder", "RateScout"))
    seeded.execute(text("UPDATE submission SET affiliate_id = :r WHERE id = :id"), {"r": ratescout, "id": PRIYA_EMAIL})
    seeded.commit()  # RateScout now has a submission, so an empty answer means "not allowed", not "none exist"

    assert ids(client, sam_lendfinder(seeded), affiliate_id=ratescout) == []
    assert counts(client, sam_lendfinder(seeded), affiliate_id=ratescout) == {"needs_review": 0, "waiting": 0, "done": 0}
    # Control: the partner of the role being used.
    assert ids(client, sam_lendfinder(seeded), affiliate_id=lendfinder) == [SAM_LANDING]
    assert counts(client, sam_lendfinder(seeded), affiliate_id=lendfinder) == {"needs_review": 1, "waiting": 0, "done": 0}
    # And the reviewer sees RateScout's work through the same filter.
    assert ids(client, maya(seeded), affiliate_id=ratescout) == [PRIYA_EMAIL]


def test_due_filters_use_the_launch_date(client, seeded):
    set_launch(seeded, PRIYA_EMAIL, -2)
    set_launch(seeded, SAM_LANDING, 2)
    set_launch(seeded, JORDAN_POST, 10)
    assert ids(client, maya(seeded), due="overdue") == [PRIYA_EMAIL]
    assert ids(client, maya(seeded), due="next_3_days") == [SAM_LANDING]
    assert ids(client, maya(seeded), due="this_week") == [SAM_LANDING]
    assert ids(client, maya(seeded), due="later") == [JORDAN_POST]


def test_finished_work_is_never_overdue(client, seeded):
    set_launch(seeded, JORDAN_POST, -5)
    decide(client, maya(seeded), JORDAN_POST, "approve")
    assert ids(client, maya(seeded), due="overdue") == []


def test_product_channel_and_partner_filters(client, seeded):
    assert ids(client, maya(seeded), product="credit_card") == [JORDAN_POST]
    assert ids(client, maya(seeded), channel="landing_page") == [SAM_LANDING]
    lendfinder = seeded.get(Submission, SAM_LANDING).affiliate_id
    assert ids(client, maya(seeded), affiliate_id=lendfinder) == [SAM_LANDING]
    assert ids(client, maya(seeded), product="personal_loan", channel="email") == [PRIYA_EMAIL]


def test_mine_means_submitted_or_wrote_a_version(client, seeded):
    jordan_marketer = as_(seeded, "Jordan Lee", Role.MARKETER)
    assert ids(client, priya(seeded), mine=True) == [PRIYA_EMAIL]
    assert ids(client, jordan_marketer, mine=True) == [JORDAN_POST]

    jordan = seeded.scalar(select(User).where(User.name == "Jordan Lee"))
    seeded.add(SubmissionVersion(submission_id=PRIYA_EMAIL, version_no=2, copy_text="Rates from 5.99% APR.", created_by_id=jordan.id))
    seeded.commit()
    assert ids(client, jordan_marketer, mine=True) == [PRIYA_EMAIL, JORDAN_POST]


def test_rows_say_which_are_yours(client, seeded):
    rows = {r["id"]: r["yours"] for r in client.get("/api/submissions", headers=as_(seeded, "Jordan Lee", Role.REVIEWER)).json()}
    assert rows == {SAM_LANDING: False, PRIYA_EMAIL: False, JORDAN_POST: True}


def test_rows_count_accepted_flags_to_fix(client, seeded):
    first, _ = flags_of(seeded, PRIYA_EMAIL)
    decide_flag(client, maya(seeded), first.id, "accept")
    row = next(r for r in client.get("/api/submissions", headers=priya(seeded)).json() if r["id"] == PRIYA_EMAIL)
    assert (row["open_flags"], row["accepted_flags"], row["total_flags"]) == (1, 1, 2)


def test_done_shows_the_most_recent_first(client, seeded):
    decide(client, maya(seeded), JORDAN_POST, "approve")
    decide(client, maya(seeded), SAM_LANDING, "reject", shared="Guaranteed approval")
    seeded.execute(text("UPDATE submission SET updated_at = now() - interval '1 day' WHERE id = :id"), {"id": JORDAN_POST})
    seeded.commit()
    assert ids(client, maya(seeded), tab="done") == [SAM_LANDING, JORDAN_POST]


@pytest.mark.parametrize(("param", "value"), [("tab", "inbox"), ("due", "yesterday"), ("product", "crypto"), ("channel", "fax"), ("affiliate_id", "x"), ("mine", "maybe")])
def test_unknown_filter_values_are_422(client, seeded, param, value):
    for path in ("/api/submissions", "/api/submissions/counts"):
        response = client.get(path, params={param: value}, headers=maya(seeded))
        assert response.status_code == 422, (path, response.text)
        body = response.json()
        assert body["code"] == "invalid_input"
        assert body["errors"][0]["field"] == param


def test_counts_need_a_session(client, seeded):
    assert client.get("/api/submissions/counts").status_code == 401
