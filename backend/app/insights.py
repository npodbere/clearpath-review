"""Recurring issues: which rules reviewers keep confirming, and for which partners. This is what
compliance uses to coach a team or a partner, so the same mistakes stop coming back (fewer review
rounds is the throughput goal)."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, aliased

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
    """Issues reviewers confirmed in the last `days` days, by their latest decision.

    One issue is a flag together with the copies carried over from it to later versions. A
    decision is carried to at most one flag on the next version, so each issue has exactly one
    latest flag: the one nothing was carried from yet. Only that flag's decision counts:
    - confirmed (accepted), dated in the period: counted once. A decision that was only carried
      over keeps its original date; one reopened and confirmed again is dated when re-confirmed.
    - reopened or dismissed on a later version: not counted, though the earlier version still
      records the confirmation (the audit log keeps the full story).
    - confirmed and then fixed (no flag on the next version): counted, it was a real mistake.

    `total` counts every such issue, including internal submissions (which have no partner) and
    rules beyond the top `limit` shown in `by_rule`; `by_rule` and `by_partner` are the top `limit`."""
    since = datetime.now(UTC) - timedelta(days=days)
    later = aliased(Flag)
    latest = ~exists().where(later.carried_from_flag_id == Flag.id)
    confirmed = (Flag.status == FlagStatus.ACCEPTED, Flag.decided_at >= since, Flag.rule_code.is_not(None), latest)
    issue = func.count(Flag.id)

    # One query, grouped by rule and partner, so `total`, `by_rule` and `by_partner` all come from
    # the same snapshot of the data.
    rows = session.execute(
        select(Flag.rule_code, Affiliate.id, Affiliate.name, issue)
        .select_from(Flag)
        .join(SubmissionVersion, SubmissionVersion.id == Flag.version_id)
        .join(Submission, Submission.id == SubmissionVersion.submission_id)
        .outerjoin(Affiliate, Affiliate.id == Submission.affiliate_id)
        .where(*confirmed)
        .group_by(Flag.rule_code, Affiliate.id, Affiliate.name)
    ).all()
    by_rule: dict[str, int] = defaultdict(int)
    by_partner: dict[tuple[int, str], int] = defaultdict(int)
    for rule_code, affiliate_id, name, n in rows:
        by_rule[rule_code] += n
        if affiliate_id is not None:  # internal submissions have no partner
            by_partner[(affiliate_id, name)] += n
    top_rules = sorted(by_rule.items(), key=lambda r: (-r[1], r[0]))[:limit]
    top_partners = sorted(by_partner.items(), key=lambda p: (-p[1], p[0][1]))[:limit]
    return RecurringIssues(
        days=days,
        total=sum(by_rule.values()),  # one latest flag per issue, so no double count
        by_rule=[RuleCount(code, RULE_TITLES.get(code, code), n) for code, n in top_rules],
        by_partner=[PartnerCount(aid, name, n) for (aid, name), n in top_partners],
    )
