"""The sample data: the people the demo needs, and the full set of submissions with history."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.models import Affiliate, Membership, ReviewEvent, Role, Submission, SubmissionStatus, User
from app.seed import seed
from tests.people import alex, maya, priya, sam_lendfinder, sam_ratescout


def test_seed_can_run_twice(session):
    seed(session)
    seed(session)
    assert session.query(User).count() == 7
    assert session.query(Affiliate).count() == 4
    assert session.query(Membership).count() == 9


def test_seed_has_the_people_the_demo_needs(session):
    seed(session)
    jordan = session.query(User).filter_by(name="Jordan Lee").one()
    assert {m.role for m in jordan.memberships} == {Role.MARKETER, Role.REVIEWER}

    sam = session.query(User).filter_by(name="Sam Ortiz").one()
    assert {m.affiliate.name for m in sam.memberships} == {"LendFinder", "RateScout"}

    reviewers = session.query(Membership).filter_by(role=Role.REVIEWER).count()
    assert reviewers >= 2, "a second reviewer is needed to review Jordan's work"


def test_seed_if_empty_fills_an_empty_database(session):
    from app.seed import seed_if_empty

    assert seed_if_empty(session) is True
    assert session.query(User).count() == 7


def test_seed_if_empty_never_wipes_existing_data(session):
    from app.seed import seed_if_empty

    seed(session)
    session.get(Submission, 1).title = "Edited in the demo"
    session.commit()
    assert seed_if_empty(session) is False
    assert session.get(Submission, 1).title == "Edited in the demo"


# --- the full demo: every screen has something to show -------------------------------------------

@pytest.fixture
def demo(session):
    seed(session)
    return session


def by_title(session, title: str) -> int:
    return session.scalar(select(Submission.id).where(Submission.title == title))


def counts(client, headers, **params) -> dict:
    response = client.get("/api/submissions/counts", params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_demo_has_every_status(demo):
    statuses = [s.status for s in demo.scalars(select(Submission))]
    assert len(statuses) == 13
    assert {status: statuses.count(status) for status in set(statuses)} == {
        SubmissionStatus.IN_REVIEW: 6,
        SubmissionStatus.CHANGES_REQUESTED: 3,
        SubmissionStatus.APPROVED: 3,
        SubmissionStatus.REJECTED: 1,
    }


def test_reviewer_home_has_late_soon_updated_and_waiting_work(client, demo):
    assert counts(client, maya(demo), due="overdue") == {"needs_review": 1, "waiting": 1, "done": 0}
    assert counts(client, maya(demo), due="next_3_days") == {"needs_review": 3, "waiting": 1, "done": 0}
    assert counts(client, maya(demo), updated=True) == {"needs_review": 1, "waiting": 0, "done": 0}
    assert counts(client, maya(demo)) == {"needs_review": 6, "waiting": 3, "done": 4}
    assert counts(client, alex(demo), updated=True)["needs_review"] == 0  # Alex's reviews are all settled


def test_submitter_homes_show_their_own_work(client, demo):
    assert counts(client, priya(demo), mine=True) == {"needs_review": 1, "waiting": 1, "done": 1}
    assert counts(client, sam_lendfinder(demo), due="next_3_days") == {"needs_review": 1, "waiting": 1, "done": 0}
    rows = client.get("/api/submissions", headers=sam_ratescout(demo)).json()
    assert [r["title"] for r in rows] == ["RateScout personal loan rates post"]


def test_recurring_issues_have_rules_and_partners(client, demo):
    body = client.get("/api/insights/recurring-issues", headers=maya(demo)).json()
    assert body["total"] == 12
    assert body["by_rule"][0] == {"rule_code": "AFFILIATE_DISCLOSURE", "title": "Missing advertising disclosure", "count": 3}
    assert body["by_partner"][0] == {"affiliate_id": body["by_partner"][0]["affiliate_id"], "name": "CardCompare", "count": 4}


def test_resubmission_shows_what_changed_and_carries_the_dismissal(client, demo):
    detail = client.get(f"/api/submissions/{by_title(demo, 'Rewards card comparison page')}", headers=maya(demo)).json()
    assert (detail["current_version"]["version_no"], detail["baseline"]["version_no"]) == (2, 1)
    assert [(f["rule_code"], f["status"], f["carried_over"]) for f in detail["flags"]] == [("URGENCY_NO_DATE", "dismissed", True)]
    assert detail["allowed_actions"]["approve"]["allowed"] is True  # the carried decision is all it needed


def test_restart_links_to_the_rejected_original(client, demo):
    restarted = client.get(f"/api/submissions/{by_title(demo, 'Homebuyer prequalification email')}", headers=maya(demo)).json()
    assert restarted["based_on_submission_id"] == by_title(demo, "Homebuyer congratulations email")
    assert restarted["flags"] == []


def test_history_is_spread_over_the_past_weeks_in_order(demo):
    sid = by_title(demo, "RateScout personal loan rates post")
    times = list(demo.scalars(select(ReviewEvent.created_at).where(ReviewEvent.submission_id == sid).order_by(ReviewEvent.id)))
    assert times == sorted(times)
    newest = demo.scalar(text("SELECT now()"))
    assert 13 < (newest - times[0]).days <= 14  # submitted two weeks ago
    assert 9 < (newest - times[-1]).days <= 10  # approved ten days ago


def test_the_audit_trail_is_locked_again_after_seeding(demo):
    with pytest.raises(DBAPIError):
        demo.execute(text("UPDATE review_event SET note = 'edited'"))
    demo.rollback()
