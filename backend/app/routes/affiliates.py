"""The partners this role may filter by: all of them for reviewers, your own for an affiliate,
none for marketers (who never see affiliate work)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Actor, get_actor
from app.db import get_session
from app.models import Affiliate, Role

router = APIRouter(prefix="/api", tags=["affiliates"])


class AffiliateOut(BaseModel):
    id: int
    name: str


@router.get("/affiliates", response_model=list[AffiliateOut])
def list_affiliates(actor: Actor = Depends(get_actor), session: Session = Depends(get_session)) -> list[AffiliateOut]:
    query = select(Affiliate).order_by(Affiliate.name)
    if actor.role is Role.AFFILIATE:
        query = query.where(Affiliate.id == actor.affiliate_id)
    elif actor.role is not Role.REVIEWER:
        return []
    return [AffiliateOut(id=a.id, name=a.name) for a in session.scalars(query)]
