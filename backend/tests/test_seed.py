from app.models import Affiliate, Membership, Role, User
from app.seed import seed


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
    from app.models import Submission
    from app.seed import seed_if_empty

    seed(session)
    session.get(Submission, 1).title = "Edited in the demo"
    session.commit()
    assert seed_if_empty(session) is False
    assert session.get(Submission, 1).title == "Edited in the demo"
