"""The rules. Illustrative examples of common consumer-finance marketing issues, not legal advice:
in real life compliance owns this list. Adding a rule = one entry here + its tests.

Three kinds of checks:
- FORBIDDEN: a phrase that shouldn't appear ("guaranteed approval"). Highlights the phrase.
- NEEDS_COMPANION: a phrase that needs something else in the same sentence ("5.99%" needs "APR").
  Highlights the trigger.
- REQUIRED: something the copy must contain somewhere (a disclosure). A whole-copy finding.
"""

import calendar
import enum
import re
from dataclasses import dataclass
from typing import Protocol

from app.models import Channel, Product, Severity

FLAGS = re.IGNORECASE


class Matcher(Protocol):
    """Anything with re.Pattern's search(): a compiled pattern, or a pattern with extra checks."""

    def search(self, text: str) -> object | None: ...


class Kind(enum.Enum):
    FORBIDDEN = "forbidden"
    NEEDS_COMPANION = "needs_companion"
    REQUIRED = "required"


@dataclass(frozen=True)
class Rule:
    code: str
    kind: Kind
    severity: Severity
    title: str
    explanation: str
    suggested_fix: str
    triggers: tuple[re.Pattern[str], ...] = ()
    # NEEDS_COMPANION: any of these in the same sentence clears the trigger.
    # REQUIRED: any of these anywhere in the copy satisfies the rule.
    companions: tuple[Matcher, ...] = ()
    products: frozenset[Product] | None = None  # None = every product
    channels: frozenset[Channel] | None = None  # None = every channel
    affiliate_only: bool = False


# --- pattern helpers -------------------------------------------------------------------------

def _word(word: str) -> str:
    """A word that still matches with hyphens slipped between its letters ("guaran-teed")."""
    return "-?".join(re.escape(ch) for ch in word)


def phrase(*alternatives: str) -> re.Pattern[str]:
    """Whole-word phrases. Words may be separated by spaces or hyphens, or run together
    ("pre approved", "pre-approved", "preapproved")."""
    options = ["[ -]*".join(_word(w) for w in alt.split()) for alt in alternatives]
    return re.compile(rf"(?<!\w)(?:{'|'.join(options)})(?!\w)", FLAGS)


def regex(pattern: str, flags: int = FLAGS) -> re.Pattern[str]:
    return re.compile(pattern, flags)


# "APR" in capitals only (so "Apr 30" isn't an APR), or spelled out.
APR = (regex(r"(?<!\w)APR(?!\w)", 0), phrase("annual percentage rate"))
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
MONTH_NUMBERS = {name: i for i, name in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


class EndDate:
    """An end date that could exist: "May 31", "Dec. 1st", "12/31", "12/31/2026", "31 December".
    "Dec 45", "13/45" and "Feb 30" look like dates but don't count, and neither do fractions in a
    discount ("1/2 off", "1/2 price")."""

    PATTERN = regex(
        rf"(?<!\w)(?P<month_a>{MONTH})\.? (?P<day_a>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)"
        r"|(?<![\d/])(?P<month_b>\d{1,2})/(?P<day_b>\d{1,2})(?:/\d{2,4})?(?![\d/])(?! ?(?:off|price)\b)"
        rf"|(?<!\d)(?P<day_c>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<month_c>{MONTH})(?!\w)"
    )

    def search(self, text: str) -> re.Match[str] | None:
        return next((m for m in self.PATTERN.finditer(text) if self._possible(m)), None)

    @staticmethod
    def _possible(m: re.Match[str]) -> bool:
        if m["month_b"]:
            month, day = int(m["month_b"]), int(m["day_b"])
        else:
            month = MONTH_NUMBERS[(m["month_a"] or m["month_c"])[:3].lower()]
            day = int(m["day_a"] or m["day_c"])
        # A leap year, so "Feb 29" counts: the year is often left out.
        return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(2028, month)[1]


DATE = EndDate()

# --- the rules -------------------------------------------------------------------------------

RULES: tuple[Rule, ...] = (
    Rule(
        code="NO_GUARANTEE",
        kind=Kind.FORBIDDEN,
        severity=Severity.HIGH,
        title="Promises approval",
        explanation="Approval depends on credit review, so marketing can't promise it to everyone.",
        suggested_fix='Remove the promise, or qualify it: "Check your rate in minutes. Subject to credit approval."',
        triggers=(
            phrase(
                "guaranteed approval",
                "approval guaranteed",
                "guaranteed to be approved",
                "guaranteed to get approved",
                "everyone is approved",
                "everyone gets approved",
                "everyone approved",
                "100% approval",
                "no one is turned down",
                "no one is denied",
            ),
        ),
    ),
    Rule(
        code="NO_CREDIT_CHECK",
        kind=Kind.FORBIDDEN,
        severity=Severity.HIGH,
        title='Says "no credit check"',
        explanation="ClearPath checks credit before approving, so this claim is misleading.",
        suggested_fix='Say what is true: "Checking your rate won\'t affect your credit score."',
        triggers=(phrase("no credit check", "no credit checks", "without a credit check", "without credit checks"),),
    ),
    Rule(
        code="PREAPPROVED_VS_PREQUAL",
        kind=Kind.FORBIDDEN,
        severity=Severity.HIGH,
        title='Says "pre-approved" without a firm offer',
        explanation='"Pre-approved" implies a firm offer of credit. Marketing that isn\'t one has to say prequalify.',
        suggested_fix='Use "See if you prequalify" or "Check your offers".',
        triggers=(phrase("pre approved", "pre approval", "already approved", "you've been approved", "you have been approved"),),
        products=frozenset({Product.MORTGAGE_PREQUAL, Product.CREDIT_CARD}),
    ),
    Rule(
        code="RATE_NEEDS_APR",
        kind=Kind.NEEDS_COMPANION,
        severity=Severity.HIGH,
        title="Rate shown without APR",
        explanation="A rate must be stated as an APR, in the same sentence it's advertised.",
        suggested_fix='State it as an APR with the range, e.g. "5.99%–24.99% APR".',
        # A percentage, except cash back ("2% cash back"), discounts ("10% off") and "100% approval"
        # (that one is NO_GUARANTEE's).
        triggers=(regex(r"(?<![\w.])\d{1,3}(?:\.\d+)? ?%(?! ?(?:cash ?)?back\b| ?off\b| ?approv)"),),
        companions=APR,
    ),
    Rule(
        code="PAYMENT_TRIGGER",
        kind=Kind.NEEDS_COMPANION,
        severity=Severity.MEDIUM,
        title="Payment or term without the APR",
        explanation="A monthly payment, term length or down payment needs the APR stated with it, in the same sentence.",
        suggested_fix='Add the APR in the same sentence, e.g. "$199/month for 36 months at 9.99% APR", or remove the payment.',
        triggers=(
            regex(r"\$ ?\d[\d,]*(?:\.\d{2})? ?(?:/ ?|per |a )(?:mo|month)(?!\w)"),
            regex(r"(?<![\w.])\d{1,3}[ -]?(?:months?|mos?)(?!\w)"),
            regex(r"\$ ?0 down(?!\w)"),
            phrase("no down payment", "zero down"),
        ),
        companions=APR,
        products=frozenset({Product.PERSONAL_LOAN}),
    ),
    Rule(
        code="URGENCY_NO_DATE",
        kind=Kind.NEEDS_COMPANION,
        severity=Severity.MEDIUM,
        title="Urgency without an end date",
        explanation="Pressure to act now is only acceptable when the offer really ends, on a stated date.",
        suggested_fix='Add the end date ("Offer ends Dec 31") or remove the urgency.',
        triggers=(
            phrase("act now", "act fast", "limited time", "today only", "ends soon", "hurry", "last chance", "don't miss out", "before it's too late"),
        ),
        companions=(DATE,),
    ),
    Rule(
        code="AFFILIATE_DISCLOSURE",
        kind=Kind.REQUIRED,
        severity=Severity.HIGH,
        title="Missing advertising disclosure",
        explanation="Affiliate marketing must say it's paid advertising for ClearPath.",
        suggested_fix='Add: "Advertising partner of ClearPath Financial. We may be paid when you apply."',
        companions=(phrase("advertising partner", "paid advertisement", "advertiser disclosure"),),
        affiliate_only=True,
    ),
)

# MISSING_DISCLOSURE: one rule code, with a different key phrase per product.
DISCLOSURES: dict[Product, tuple[str, str]] = {
    Product.PERSONAL_LOAN: ("subject to credit approval", "All loans are subject to credit approval."),
    Product.CREDIT_CARD: ("rates and fees", "See rates and fees for terms and conditions."),
    Product.MORTGAGE_PREQUAL: ("NMLS", "ClearPath Financial, NMLS #000000. Prequalification is not a commitment to lend."),
}


def _disclosure_rule(product: Product, key_phrase: str, line: str) -> Rule:
    if key_phrase == "NMLS":
        companions = (regex(r"(?<!\w)NMLS(?!\w)", 0),)  # an acronym: capitals only
    else:
        companions = (phrase(key_phrase, key_phrase.replace(" and ", " & ")),)
    return Rule(
        code="MISSING_DISCLOSURE",
        kind=Kind.REQUIRED,
        severity=Severity.HIGH,
        title="Missing required disclosure",
        explanation=f'Every piece for this product must include its required disclosure, with "{key_phrase}".',
        suggested_fix=f'Add the approved line: "{line}"',
        companions=companions,
        products=frozenset({product}),
    )


RULES = RULES + tuple(_disclosure_rule(p, key, line) for p, (key, line) in DISCLOSURES.items())
