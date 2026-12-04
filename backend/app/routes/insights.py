"""Insights for compliance reviewers (the dashboard's "recurring issues" card)."""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import Actor, require_role
from app.db import get_session
from app.insights import recurring_issues
from app.models import Role

router = APIRouter(prefix="/api/insights", tags=["insights"])


class RuleCountOut(BaseModel):
    rule_code: str
    title: str
    count: int


class PartnerCountOut(BaseModel):
    affiliate_id: int
    name: str
    count: int


class RecurringIssuesOut(BaseModel):
    days: int
    # Every confirmed issue in the period, internal submissions and rules outside the top 5 included.
    total: int
    by_rule: list[RuleCountOut]
    by_partner: list[PartnerCountOut]


@router.get("/recurring-issues", response_model=RecurringIssuesOut)
def get_recurring_issues(
    days: int = Query(30, ge=1, le=365),
    _: Actor = Depends(require_role(Role.REVIEWER)),
    session: Session = Depends(get_session),
) -> RecurringIssuesOut:
    """Issues reviewers confirmed in the last `days` days, by rule and by partner (top 5 each)."""
    r = recurring_issues(session, days)
    return RecurringIssuesOut(
        days=r.days,
        total=r.total,
        by_rule=[RuleCountOut(rule_code=x.rule_code, title=x.title, count=x.count) for x in r.by_rule],
        by_partner=[PartnerCountOut(affiliate_id=x.affiliate_id, name=x.name, count=x.count) for x in r.by_partner],
    )
