"""Recurring issues: which rules reviewers keep confirming, and for which partners. This is what
compliance uses to coach a team or a partner, so the same mistakes stop coming back (fewer review
rounds is the throughput goal)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.models import Affiliate, Flag, FlagStatus, Submission, SubmissionVersion
from app.rules.catalog import RULES

# Today's title for each rule (a flag keeps the title it was raised with; a rule no longer in the
# catalog shows its code).
RULE_TITLES = {rule.code: rule.title for rule in RULES}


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
    """Issues reviewers confirmed in the last `days` days.

    One issue is one flag together with the copies carried over from it to later versions (they
    share the first flag of the chain). It counts once if any of them was confirmed in the period:
    a decision that was only carried over keeps its original date, and a carried flag that was
    reopened and confirmed again counts as confirmed on that later date.

    `total` counts every such issue, including internal submissions (which have no partner) and
    rules beyond the top `limit` shown in `by_rule`; `by_rule` and `by_partner` are the top `limit`."""
    since = datetime.now(UTC) - timedelta(days=days)
    chain = select(Flag.id.label("flag_id"), Flag.id.label("first_id")).where(Flag.carried_from_flag_id.is_(None)).cte("chain", recursive=True)
    chain = chain.union_all(select(Flag.id, chain.c.first_id).join(chain, Flag.carried_from_flag_id == chain.c.flag_id))
    issue = func.count(distinct(chain.c.first_id))
    confirmed = (Flag.status == FlagStatus.ACCEPTED, Flag.decided_at >= since, Flag.rule_code.is_not(None))

    rule_rows = session.execute(
        select(Flag.rule_code, issue).join(chain, chain.c.flag_id == Flag.id).where(*confirmed).group_by(Flag.rule_code).order_by(issue.desc(), Flag.rule_code)
    ).all()
    partner_rows = session.execute(
        select(Affiliate.id, Affiliate.name, issue)
        .select_from(Flag)
        .join(chain, chain.c.flag_id == Flag.id)
        .join(SubmissionVersion, SubmissionVersion.id == Flag.version_id)
        .join(Submission, Submission.id == SubmissionVersion.submission_id)
        .join(Affiliate, Affiliate.id == Submission.affiliate_id)
        .where(*confirmed)
        .group_by(Affiliate.id, Affiliate.name)
        .order_by(issue.desc(), Affiliate.name)
        .limit(limit)
    ).all()
    return RecurringIssues(
        days=days,
        total=sum(n for _, n in rule_rows),  # an issue keeps one rule along its chain, so no double count
        by_rule=[RuleCount(code, RULE_TITLES.get(code, code), n) for code, n in rule_rows[:limit]],
        by_partner=[PartnerCount(aid, name, n) for aid, name, n in partner_rows],
    )
