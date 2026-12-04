"""The database enforces the rules that must never break, even if application code has a bug."""

import pytest
from alembic import command
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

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


@pytest.mark.parametrize("reason", [None, "", "  ", "\t", "\n", " \t\r\n "])
def test_dismissed_flag_needs_a_reason(session, version, people, reason):
    _, _, reviewer = people
    session.add(_flag(version, status=FlagStatus.DISMISSED, decided_by_id=reviewer.id, decided_at=text("now()"), decision_reason=reason))
    with pytest.raises(IntegrityError, match="dismissed_has_reason"):
        session.commit()


def test_dismissed_flag_with_a_reason_is_accepted(session, version, people):
    _, _, reviewer = people
    session.add(_flag(version, status=FlagStatus.DISMISSED, decided_by_id=reviewer.id, decided_at=text("now()"), decision_reason="APR is in the footnote"))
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


# The version's copy is "Rates as low as 5.99%." (22 characters); "5.99%" is at 16-21.


def test_highlight_matching_the_copy_is_accepted(session, version):
    session.add(_flag(version, start_pos=16, end_pos=21, matched_text="5.99%"))
    session.commit()


@pytest.mark.parametrize(("start", "end"), [(16, 23), (30, 35), (0, 100)])
def test_highlight_outside_the_copy_is_rejected(session, version, start, end):
    session.add(_flag(version, start_pos=start, end_pos=end, matched_text="x" * (end - start)))
    with pytest.raises(IntegrityError, match="outside the copy"):
        session.commit()


@pytest.mark.parametrize(("start", "end", "matched"), [(16, 21, "6.99%"), (15, 20, "5.99%"), (16, 21, "5.99")])
def test_highlight_text_must_match_the_copy(session, version, start, end, matched):
    session.add(_flag(version, start_pos=start, end_pos=end, matched_text=matched))
    with pytest.raises(IntegrityError, match="doesn't match the copy"):
        session.commit()


def test_highlight_cannot_be_moved_off_its_text(session, version):
    flag = _flag(version)
    session.add(flag)
    session.commit()
    flag.start_pos, flag.end_pos = 0, 5  # "Rates", but matched_text is still "5.99%"
    with pytest.raises(IntegrityError, match="doesn't match the copy"):
        session.commit()


def test_highlight_counts_characters_not_bytes(session, people):
    _, marketer, _ = people
    submission = Submission(title="Accents", product=Product.PERSONAL_LOAN, channel=Channel.EMAIL, submitted_by_id=marketer.id, launch_date="2026-12-10")
    session.add(submission)
    session.flush()
    v = SubmissionVersion(submission_id=submission.id, version_no=1, copy_text="Café: 5.99% — act now", created_by_id=marketer.id)
    session.add(v)
    session.commit()
    copy = v.copy_text
    start = copy.index("5.99%")  # Python counts characters, like Postgres char_length
    session.add(_flag(v, start_pos=start, end_pos=start + 5, matched_text="5.99%"))
    session.commit()


def test_highlight_on_a_missing_version_is_rejected(session, version):
    session.add(_flag(version, version_id=version.id + 1000))
    with pytest.raises(IntegrityError, match="isn't visible"):
        session.commit()


def test_highlight_on_another_transactions_uncommitted_version_is_rejected(test_engine, people):
    """Transaction A creates a version but hasn't committed. A flag from transaction B can't be
    checked against copy it can't see, so it's rejected instead of waiting for A to commit."""
    _, marketer, _ = people
    with test_engine.connect() as conn_a, test_engine.connect() as conn_b:
        a = Session(bind=conn_a)
        submission = Submission(title="Pending", product=Product.PERSONAL_LOAN, channel=Channel.EMAIL, submitted_by_id=marketer.id, launch_date="2026-12-10")
        a.add(submission)
        a.flush()
        pending = SubmissionVersion(submission_id=submission.id, version_no=1, copy_text="Rates as low as 5.99%.", created_by_id=marketer.id)
        a.add(pending)
        a.flush()  # written in transaction A, not committed

        b = Session(bind=conn_b)
        b.add(_flag(pending))
        with pytest.raises(IntegrityError, match="isn't visible"):
            b.flush()
        b.rollback()
        a.rollback()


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


@pytest.mark.parametrize("copy", [" ", "   ", "\t", "\n", "\r\n", " \t\n "])
def test_whitespace_only_copy_is_rejected(session, version, people, copy):
    _, marketer, _ = people
    session.add(SubmissionVersion(submission_id=version.submission_id, version_no=2, copy_text=copy, created_by_id=marketer.id))
    with pytest.raises(IntegrityError, match="copy_not_blank"):
        session.commit()


@pytest.mark.parametrize("copy", ["x", "  Apply today  ", "\tLine one\nLine two"])
def test_copy_with_text_is_accepted(session, version, people, copy):
    _, marketer, _ = people
    session.add(SubmissionVersion(submission_id=version.submission_id, version_no=2, copy_text=copy, created_by_id=marketer.id))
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


def test_deleting_a_submission_cannot_remove_its_audit_trail(session, event):
    # Deleting the submission would cascade to its events; the append-only trigger stops it.
    with pytest.raises(DBAPIError):
        session.execute(delete(Submission).where(Submission.id == event.submission_id))
        session.commit()
    session.rollback()
    assert session.scalar(select(ReviewEvent.id).where(ReviewEvent.id == event.id)) == event.id


# --- migrations ------------------------------------------------------------------------------


def test_migrations_downgrade_and_upgrade_cleanly(alembic_config, test_engine):
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")
