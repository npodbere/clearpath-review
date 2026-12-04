"""Recurring issues: which rules reviewers keep confirming, and for which partners. This is what
compliance uses to coach a team or a partner, so the same mistakes stop coming back (fewer review
rounds is the throughput goal)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Affiliate, Flag, FlagStatus, Submission, SubmissionVersion


@dataclass(frozen=True)
class RuleCount:
    rule_code: str
    title: str
    count: int


@dataclass(frozen=True)
class PartnerCount:
    affiliate_id: int
    name: str
    count: int


@dataclass(frozen=True)
class RecurringIssues:
    days: int
    total: int
    by_rule: list[RuleCount]
    by_partner: list[PartnerCount]


def recurring_issues(session: Session, days: int, limit: int = 5) -> RecurringIssues:
    """Issues reviewers confirmed in the last `days` days. Each confirmation counts once: a
    decision carried over to a new version is the same issue, not a new one."""
    since = datetime.now(UTC) - timedelta(days=days)
    confirmed = (Flag.status == FlagStatus.ACCEPTED, Flag.carried_from_flag_id.is_(None), Flag.decided_at >= since, Flag.rule_code.is_not(None))

    rule_rows = session.execute(
        select(Flag.rule_code, func.min(Flag.title), func.count())
        .where(*confirmed)
        .group_by(Flag.rule_code)
        .order_by(func.count().desc(), Flag.rule_code)
    ).all()
    partner_rows = session.execute(
        select(Affiliate.id, Affiliate.name, func.count())
        .select_from(Flag)
        .join(SubmissionVersion, SubmissionVersion.id == Flag.version_id)
        .join(Submission, Submission.id == SubmissionVersion.submission_id)
        .join(Affiliate, Affiliate.id == Submission.affiliate_id)
        .where(*confirmed)
        .group_by(Affiliate.id, Affiliate.name)
        .order_by(func.count().desc(), Affiliate.name)
        .limit(limit)
    ).all()
    return RecurringIssues(
        days=days,
        total=sum(n for _, _, n in rule_rows),
        by_rule=[RuleCount(code, title, n) for code, title, n in rule_rows[:limit]],
        by_partner=[PartnerCount(aid, name, n) for aid, name, n in partner_rows],
    )
