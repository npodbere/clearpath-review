"""Business dates. ClearPath is a US company, so "today" (for launch dates and "overdue") is
today in Pacific time, not on the server's clock."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

BUSINESS_TZ = ZoneInfo("America/Los_Angeles")


def today() -> date:
    return datetime.now(BUSINESS_TZ).date()
