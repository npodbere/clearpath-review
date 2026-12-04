"""The database enforces the rules that must never break, even if application code has a bug."""

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import (
    Affiliate,
    Channel,
    EventType,
    Flag,
    FlagSource,
    FlagStatus,
    Membership,
    Product,
    ReviewEvent,
    Role,
    Severity,
    Submission,
    SubmissionVersion,
    User,
    Visibility,
)


@pytest.fixture
def people(session):
    affiliate = Affiliate(name="LendFinder")
    marketer = User(name="Priya", email="priya@clearpath.example")
    reviewer = User(name="Maya", email="maya@clearpath.example")
    session.add_all([affiliate, marketer, reviewer])
    session.commit()
    return affiliate, marketer, reviewer


@pytest.fixture
def version(session, people):
    _, marketer, _ = people
    submission = Submission(
        title="Spring loan email",
        product=Product.PERSONAL_LOAN,
        channel=Channel.EMAIL,
        submitted_by_id=marketer.id,
        launch_date="2026-12-10",
    )
    session.add(submission)
    session.flush()
    v = SubmissionVersion(
        submission_id=submission.id, version_no=1, copy_text="Rates as low as 5.99%.", created_by_id=marketer.id
    )
    session.add(v)
    session.commit()
    return v


def _flag(version, **overrides) -> Flag:
    values = dict(
        version_id=version.id,
        source=FlagSource.RULE,
        rule_code="RATE_NEEDS_APR",
        severity=Severity.HIGH,
        title="Rate shown without APR",
        explanation="A rate must be stated as an APR.",
        suggested_fix='Show it as APR, e.g. "5.99%–24.99% APR".',
        start_pos=16,
        end_pos=21,
        matched_text="5.99%",
    )
    values.update(overrides)
    return Flag(**values)


# --- memberships -----------------------------------------------------------------------------


def test_affiliate_membership_requires_an_affiliate(session, people):
    _, marketer, _ = people
    session.add(Membership(user_id=marketer.id, role=Role.AFFILIATE))
    with pytest.raises(IntegrityError, match="affiliate_iff_affiliate_role"):
        session.commit()


def test_internal_membership_cannot_name_an_affiliate(session, people):
    affiliate, marketer, _ = people
    session.add(Membership(user_id=marketer.id, role=Role.MARKETER, affiliate_id=affiliate.id))
    with pytest.raises(IntegrityError, match="affiliate_iff_affiliate_role"):
        session.commit()


def test_duplicate_internal_membership_is_rejected(session, people):
    _, marketer, _ = people
    session.add_all([Membership(user_id=marketer.id, role=Role.MARKETER), Membership(user_id=marketer.id, role=Role.MARKETER)])
    with pytest.raises(IntegrityError, match="uq_membership_user_role_affiliate"):
        session.commit()


def test_one_person_can_hold_several_roles(session, people):
    affiliate, marketer, _ = people
    session.add_all(
        [
            Membership(user_id=marketer.id, role=Role.MARKETER),
            Membership(user_id=marketer.id, role=Role.REVIEWER),
            Membership(user_id=marketer.id, role=Role.AFFILIATE, affiliate_id=affiliate.id),
        ]
    )
    session.commit()
    assert session.query(Membership).filter_by(user_id=marketer.id).count() == 3


# --- flags -----------------------------------------------------------------------------------


def test_dismissed_flag_needs_a_reason(session, version, people):
    _, _, reviewer = people
    session.add(_flag(version, status=FlagStatus.DISMISSED, decided_by_id=reviewer.id, decided_at=text("now()"), decision_reason="  "))
    with pytest.raises(IntegrityError, match="dismissed_has_reason"):
        session.commit()


def test_open_flag_cannot_have_a_decision(session, version, people):
    _, _, reviewer = people
    session.add(_flag(version, decided_by_id=reviewer.id, decided_at=text("now()")))
    with pytest.raises(IntegrityError, match="decision_matches_status"):
        session.commit()


def test_whole_copy_flag_has_no_position(session, version):
    session.add(_flag(version, rule_code="MISSING_DISCLOSURE", start_pos=None, end_pos=None, matched_text=None))
    session.commit()


@pytest.mark.parametrize(
    ("start", "end", "matched"),
    [(5, 5, "x"), (-1, 3, "x"), (2, None, "x"), (2, 6, None)],
)
def test_invalid_highlight_positions_are_rejected(session, version, start, end, matched):
    session.add(_flag(version, start_pos=start, end_pos=end, matched_text=matched))
    with pytest.raises(IntegrityError):
        session.commit()


def test_rule_flag_needs_a_rule_code(session, version):
    session.add(_flag(version, rule_code=None))
    with pytest.raises(IntegrityError, match="rule_flag_has_code"):
        session.commit()


def test_ai_flag_has_no_rule_code(session, version):
    session.add(_flag(version, source=FlagSource.AI, rule_code=None))
    session.commit()


# --- immutability ----------------------------------------------------------------------------


def test_versions_are_never_edited(session, version):
    version.copy_text = "Rates as low as 5.99% APR."
    with pytest.raises(DBAPIError, match="versions are never edited"):
        session.commit()


def test_version_numbers_are_unique_per_submission(session, version, people):
    _, marketer, _ = people
    session.add(SubmissionVersion(submission_id=version.submission_id, version_no=1, copy_text="Again", created_by_id=marketer.id))
    with pytest.raises(IntegrityError, match="uq_submission_version_number"):
        session.commit()


def test_blank_copy_is_rejected(session, version, people):
    _, marketer, _ = people
    session.add(SubmissionVersion(submission_id=version.submission_id, version_no=2, copy_text="   ", created_by_id=marketer.id))
    with pytest.raises(IntegrityError, match="copy_not_blank"):
        session.commit()


@pytest.fixture
def event(session, version, people):
    _, marketer, _ = people
    e = ReviewEvent(
        submission_id=version.submission_id,
        version_id=version.id,
        actor_id=marketer.id,
        acting_role=Role.MARKETER,
        event_type=EventType.SUBMITTED,
        visibility=Visibility.SHARED,
    )
    session.add(e)
    session.commit()
    return e


def test_audit_trail_cannot_be_edited(session, event):
    event.note = "rewritten history"
    with pytest.raises(DBAPIError, match="append-only"):
        session.commit()


def test_audit_trail_cannot_be_deleted(session, event):
    session.delete(event)
    with pytest.raises(DBAPIError, match="append-only"):
        session.commit()


# --- migrations ------------------------------------------------------------------------------


def test_migrations_downgrade_and_upgrade_cleanly(alembic_config, test_engine):
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
