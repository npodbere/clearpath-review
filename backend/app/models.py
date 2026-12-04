"""Database models.

The rules that must never be broken are enforced by the database itself (constraints and, in the
migration, triggers), not only by application code:
- an affiliate membership always names its affiliate; other roles never do
- a dismissed flag always has a reason
- versions are never edited, and the audit trail is append-only
"""

import enum
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Predictable constraint names, so migrations can refer to them.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# ---------------------------------------------------------------------------------------------
# Enumerations. Stored as strings with a CHECK constraint (not native Postgres enums), so adding
# a value later is a simple migration.
# ---------------------------------------------------------------------------------------------


class Role(enum.StrEnum):
    REVIEWER = "reviewer"
    MARKETER = "marketer"
    AFFILIATE = "affiliate"


class Product(enum.StrEnum):
    PERSONAL_LOAN = "personal_loan"
    CREDIT_CARD = "credit_card"
    MORTGAGE_PREQUAL = "mortgage_prequal"


class Channel(enum.StrEnum):
    EMAIL = "email"
    SOCIAL = "social"
    DISPLAY = "display"
    LANDING_PAGE = "landing_page"


class SubmissionStatus(enum.StrEnum):
    IN_REVIEW = "in_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class FlagSource(enum.StrEnum):
    RULE = "rule"
    AI = "ai"


class Severity(enum.StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FlagStatus(enum.StrEnum):
    OPEN = "open"
    ACCEPTED = "accepted"
    DISMISSED = "dismissed"


class EventType(enum.StrEnum):
    SUBMITTED = "submitted"
    UPDATED_DURING_REVIEW = "updated_during_review"
    RESUBMITTED = "resubmitted"
    FLAG_ACCEPTED = "flag_accepted"
    FLAG_DISMISSED = "flag_dismissed"
    FLAG_REOPENED = "flag_reopened"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    COMMENT = "comment"


class Visibility(enum.StrEnum):
    INTERNAL = "internal"  # reviewers and internal staff only
    SHARED = "shared"  # also visible to the submitter


def _enum(cls: type[enum.StrEnum], name: str) -> Enum:
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------


class Affiliate(Base):
    """An outside partner that promotes ClearPath products."""

    __tablename__ = "affiliate"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    website: Mapped[str | None] = mapped_column(String(255))


class User(Base):
    """A person. What they can do comes from their memberships, not from this row."""

    __tablename__ = "app_user"  # "user" is a reserved word in Postgres

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), unique=True)

    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")


class Membership(Base):
    """A role a person can act as. One person can have several (e.g. marketer and reviewer, or
    affiliate at two partners). Each request says which membership it acts as."""

    __tablename__ = "membership"
    __table_args__ = (
        # An affiliate membership must name its affiliate; reviewer/marketer memberships must not.
        CheckConstraint(
            "(role = 'affiliate') = (affiliate_id IS NOT NULL)",
            name="affiliate_iff_affiliate_role",
        ),
        # No duplicate memberships (NULL affiliate_id counts as a value, Postgres 15+).
        UniqueConstraint(
            "user_id",
            "role",
            "affiliate_id",
            name="uq_membership_user_role_affiliate",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    affiliate_id: Mapped[int | None] = mapped_column(ForeignKey("affiliate.id"))

    user: Mapped[User] = relationship(back_populates="memberships")
    affiliate: Mapped[Affiliate | None] = relationship()


class Submission(Base):
    """One piece of marketing going through review."""

    __tablename__ = "submission"
    __table_args__ = (
        CheckConstraint("current_version_no >= 1", name="current_version_positive"),
        Index("ix_submission_status_launch_date", "status", "launch_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    product: Mapped[Product] = mapped_column(_enum(Product, "product"))
    channel: Mapped[Channel] = mapped_column(_enum(Channel, "channel"))
    submitted_by_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    # Which partner it was submitted for (from the membership used); NULL = internal marketing.
    affiliate_id: Mapped[int | None] = mapped_column(ForeignKey("affiliate.id"), index=True)
    launch_date: Mapped[date] = mapped_column(Date)
    status: Mapped[SubmissionStatus] = mapped_column(
        _enum(SubmissionStatus, "submission_status"), default=SubmissionStatus.IN_REVIEW
    )
    current_version_no: Mapped[int] = mapped_column(Integer, default=1)
    # "Start a new submission from this copy" after a rejection.
    based_on_submission_id: Mapped[int | None] = mapped_column(ForeignKey("submission.id"))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    submitted_by: Mapped[User] = relationship()
    affiliate: Mapped[Affiliate | None] = relationship()
    versions: Mapped[list["SubmissionVersion"]] = relationship(
        back_populates="submission", order_by="SubmissionVersion.version_no"
    )


class SubmissionVersion(Base):
    """One round of the copy. Never edited after creation (a database trigger enforces it):
    flags point at character positions, which only make sense for one fixed text."""

    __tablename__ = "submission_version"
    __table_args__ = (
        UniqueConstraint("submission_id", "version_no", name="uq_submission_version_number"),
        CheckConstraint("version_no >= 1", name="version_no_positive"),
        # [^[:space:]] = at least one character that isn't whitespace (spaces, tabs, newlines...).
        CheckConstraint("copy_text ~ '[^[:space:]]'", name="copy_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submission.id", ondelete="CASCADE"))
    version_no: Mapped[int] = mapped_column(Integer)
    copy_text: Mapped[str] = mapped_column(Text)
    # Who wrote this version. Everyone who authored any version may not review the submission.
    created_by_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    created_at: Mapped[datetime] = _created_at()

    submission: Mapped[Submission] = relationship(back_populates="versions")
    created_by: Mapped[User] = relationship()
    flags: Mapped[list["Flag"]] = relationship(back_populates="version")


class Flag(Base):
    """One possible problem found in one version, by a rule or (later) by the AI pass."""

    __tablename__ = "flag"
    __table_args__ = (
        CheckConstraint("source <> 'rule' OR rule_code IS NOT NULL", name="rule_flag_has_code"),
        # Either both positions (a highlight) or neither (a whole-copy flag).
        CheckConstraint(
            # Spelled out with IS NOT NULL: a CHECK that evaluates to NULL counts as passing.
            '(start_pos IS NULL AND end_pos IS NULL) OR '
            '(start_pos IS NOT NULL AND end_pos IS NOT NULL AND start_pos >= 0 AND end_pos > start_pos)',
            name="valid_span",
        ),
        CheckConstraint(
            "(start_pos IS NULL) = (matched_text IS NULL)", name="span_has_matched_text"
        ),
        # Dismissing needs a reason; an open flag has no decision.
        CheckConstraint(
            "status <> 'dismissed' OR coalesce(decision_reason, '') ~ '[^[:space:]]'",
            name="dismissed_has_reason",
        ),
        CheckConstraint(
            "(status = 'open') = (decided_by_id IS NULL AND decided_at IS NULL)",
            name="decision_matches_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("submission_version.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[FlagSource] = mapped_column(_enum(FlagSource, "flag_source"))
    rule_code: Mapped[str | None] = mapped_column(String(64), index=True)
    severity: Mapped[Severity] = mapped_column(_enum(Severity, "severity"))
    # Copied from the rule (or written by the AI) so history stays true if rule wording changes.
    title: Mapped[str] = mapped_column(String(200))
    explanation: Mapped[str] = mapped_column(Text)
    suggested_fix: Mapped[str] = mapped_column(Text)
    # Character positions in the version's copy_text; NULL for a whole-copy flag. A database trigger
    # (see the migration) checks the range is inside the copy and that matched_text is that slice.
    start_pos: Mapped[int | None] = mapped_column(Integer)
    end_pos: Mapped[int | None] = mapped_column(Integer)
    matched_text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[FlagStatus] = mapped_column(_enum(FlagStatus, "flag_status"), default=FlagStatus.OPEN)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    # Set when the decision was carried over from the same rule + text on the previous version.
    carried_from_flag_id: Mapped[int | None] = mapped_column(ForeignKey("flag.id"))
    created_at: Mapped[datetime] = _created_at()

    version: Mapped[SubmissionVersion] = relationship(back_populates="flags")
    decided_by: Mapped[User | None] = relationship()


class ReviewEvent(Base):
    """The audit trail. Append-only: rows are never updated or deleted (a database trigger
    enforces it). Current state lives on submission and flag; history lives here."""

    __tablename__ = "review_event"
    __table_args__ = (
        Index("ix_review_event_submission_created", "submission_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submission.id", ondelete="CASCADE"))
    version_id: Mapped[int | None] = mapped_column(ForeignKey("submission_version.id"))
    actor_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    acting_role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    event_type: Mapped[EventType] = mapped_column(_enum(EventType, "event_type"))
    flag_id: Mapped[int | None] = mapped_column(ForeignKey("flag.id"))
    note: Mapped[str | None] = mapped_column(Text)
    visibility: Mapped[Visibility] = mapped_column(_enum(Visibility, "visibility"))
    created_at: Mapped[datetime] = _created_at()

    actor: Mapped[User] = relationship()
