"""The pre-check rules: what each one catches and doesn't, cleanup of dodges, and positions that
land on the original characters."""

import pytest

from app.models import Channel, Flag, FlagSource, Product, Submission, SubmissionVersion, User
from app.rules import run_rules

LOAN, CARD, MORTGAGE = Product.PERSONAL_LOAN, Product.CREDIT_CARD, Product.MORTGAGE_PREQUAL
DISCLOSED = {
    LOAN: "All loans are subject to credit approval.",
    CARD: "See rates and fees.",
    MORTGAGE: "ClearPath Financial, NMLS #000000.",
}


def highlights(copy: str, product: Product = LOAN, channel: Channel = Channel.EMAIL, affiliate: bool = False) -> list[tuple[str, str]]:
    """(rule, matched text) for highlighted findings. The product's disclosure is appended, so
    whole-copy findings don't get in the way of per-rule tables."""
    text = f"{copy}\n{DISCLOSED[product]}"
    return [(f.rule_code, f.matched_text) for f in run_rules(text, product, channel, affiliate) if not f.whole_copy]


def assert_flags(copy: str, rule: str, expected: list[str], product: Product = LOAN):
    assert [m for code, m in highlights(copy, product) if code == rule] == expected


# --- one table per rule: (copy, product, what gets highlighted) -------------------------------


@pytest.mark.parametrize(
    ("copy", "expected"),
    [
        ("Guaranteed approval for everyone.", ["Guaranteed approval"]),
        ("Approval guaranteed!", ["Approval guaranteed"]),
        ("You're guaranteed to be approved.", ["guaranteed to be approved"]),
        ("Everyone gets approved.", ["Everyone gets approved"]),
        ("100% approval, fast.", ["100% approval"]),
        ("We guarantee a fast decision.", []),  # a fast decision isn't approval
        ("Approval in minutes.", []),
    ],
)
def test_no_guarantee(copy, expected):
    assert_flags(copy, "NO_GUARANTEE", expected)


@pytest.mark.parametrize(
    ("copy", "expected"),
    [
        ("No credit check required.", ["No credit check"]),
        ("Get cash without a credit check.", ["without a credit check"]),
        ("Checking your rate won't affect your credit score.", []),
    ],
)
def test_no_credit_check(copy, expected):
    assert_flags(copy, "NO_CREDIT_CHECK", expected)


@pytest.mark.parametrize(
    ("copy", "product", "expected"),
    [
        ("You're pre-approved!", MORTGAGE, ["pre-approved"]),
        ("You're preapproved.", CARD, ["preapproved"]),
        ("Get pre approved today.", CARD, ["pre approved"]),
        ("You have been approved for a card.", CARD, ["You have been approved"]),
        ("See if you prequalify.", MORTGAGE, []),
        ("Approved by our team of experts.", MORTGAGE, []),
        ("You're pre-approved!", LOAN, []),  # this rule is for mortgage and cards
    ],
)
def test_preapproved_vs_prequal(copy, product, expected):
    assert_flags(copy, "PREAPPROVED_VS_PREQUAL", expected, product)


@pytest.mark.parametrize(
    ("copy", "product", "expected"),
    [
        ("Rates as low as 5.99%.", LOAN, ["5.99%"]),
        ("Rates from 5.99% to 24.99%.", LOAN, ["5.99%", "24.99%"]),
        ("Rates as low as 5.99% APR.", LOAN, []),
        ("Rates from 5.99%–24.99% APR.", LOAN, []),
        ("5.99% annual percentage rate.", LOAN, []),
        ("Rates as low as 5.99%. APR varies.", LOAN, ["5.99%"]),  # APR must be in the same sentence
        ("Rates as low as 5.99% on Apr 30.", LOAN, ["5.99%"]),  # "Apr" the month isn't an APR
        ("Earn 2% cash back.", CARD, []),
        ("Take 10% off your first payment.", LOAN, []),
        ("Intro rate 0% for 15 months.", CARD, ["0%"]),
    ],
)
def test_rate_needs_apr(copy, product, expected):
    assert_flags(copy, "RATE_NEEDS_APR", expected, product)


@pytest.mark.parametrize(
    ("copy", "product", "expected"),
    [
        ("Just $199/month.", LOAN, ["$199/month"]),
        ("Only $1,250.00 per month.", LOAN, ["$1,250.00 per month"]),
        ("Pay it back over 36 months.", LOAN, ["36 months"]),
        ("A 60-month loan.", LOAN, ["60-month"]),
        ("$0 down.", LOAN, ["$0 down"]),
        ("$199/month for 36 months at 9.99% APR.", LOAN, []),
        ("Just $199/month at 9.99% APR.", LOAN, []),  # the APR alone clears it
        ("Rates from 9.99% APR. Pay $199/month.", LOAN, ["$199/month"]),  # "APR." ends the sentence
        ("Just $199/month.", CARD, []),  # this rule is for personal loans
    ],
)
def test_payment_trigger(copy, product, expected):
    assert_flags(copy, "PAYMENT_TRIGGER", expected, product)


@pytest.mark.parametrize(
    ("copy", "expected"),
    [
        ("Act now!", ["Act now"]),
        ("Limited time offer.", ["Limited time"]),
        ("Hurry, rates are rising.", ["Hurry"]),
        ("Don't miss out.", ["Don't miss out"]),
        ("Limited time: offer ends Dec 31.", []),
        ("Act now, offer ends 12/31/2026.", []),
        ("Limited time, through 31st December.", []),
        ("Limited time: offer ends Dec. 1st.", []),  # "Dec." doesn't end the sentence
        ("Act now, offer ends Sept. 30.", []),
        ("Act now, offer ends Dec 31.", []),
        ("Act now, offer ends Feb 29.", []),  # possible in a leap year
        ("Act now, offer ends Dec 45.", ["Act now"]),  # impossible dates don't count
        ("Act now, offer ends Feb 30.", ["Act now"]),
        ("Act now, offer ends 13/45.", ["Act now"]),
        ("Act now, offer ends 2/30/2027.", ["Act now"]),
        ("Act now, offer ends 45th of March.", ["Act now"]),
        ("Act now and save 1/2 off.", ["Act now"]),  # a fraction in a discount isn't a date
        ("Hurry, 1/2 price today.", ["Hurry"]),
        ("Act now, offer ends 12/31/2026.", []),
        ("Act now. Offer ends Dec 31.", ["Act now"]),  # the date must be in the same sentence
        ("Act now, the offer ends in May.", ["Act now"]),  # a month alone isn't an end date
    ],
)
def test_urgency_no_date(copy, expected):
    assert_flags(copy, "URGENCY_NO_DATE", expected)


# --- whole-copy rules ------------------------------------------------------------------------


def whole_copy(copy: str, product: Product = LOAN, affiliate: bool = False) -> list[str]:
    return [f.rule_code for f in run_rules(copy, product, Channel.EMAIL, affiliate) if f.whole_copy]


def test_affiliate_disclosure_is_required_only_from_affiliates():
    copy = "Personal loans for any goal. All loans are subject to credit approval."
    assert whole_copy(copy, affiliate=True) == ["AFFILIATE_DISCLOSURE"]
    assert whole_copy(copy, affiliate=False) == []
    assert whole_copy(copy + " Advertising partner of ClearPath Financial.", affiliate=True) == []
    assert whole_copy(copy + " Paid advertisement.", affiliate=True) == []


@pytest.mark.parametrize(
    ("product", "present", "absent"),
    [
        (LOAN, "Subject to credit approval.", "Apply in minutes."),
        (CARD, "See rates & fees.", "Apply in minutes."),
        (MORTGAGE, "NMLS #000000.", "Licensed lender."),
    ],
)
def test_each_product_needs_its_disclosure(product, present, absent):
    assert whole_copy(present, product) == []
    assert whole_copy(absent, product) == ["MISSING_DISCLOSURE"]


def test_disclosure_explains_the_phrase_for_the_product():
    [finding] = [f for f in run_rules("Apply today.", MORTGAGE, Channel.SOCIAL, False) if f.whole_copy]
    assert '"NMLS"' in finding.explanation
    assert finding.start is finding.end is finding.matched_text is None


# --- cleanup of dodges, whole words, positions -----------------------------------------------


@pytest.mark.parametrize(
    "copy",
    [
        "Guaran​teed approval.",  # zero-width space inside a word
        "Guaranteed approval.",  # non-breaking space
        "Guaranteed   \t approval.",  # extra whitespace
        "Guaran-teed approval.",  # hyphen slipped into a word
        "Guaranteed­approval.",  # soft hyphen between words
    ],
)
def test_dodges_are_still_caught_and_highlight_the_original_characters(copy):
    [finding] = [f for f in run_rules(copy + " Subject to credit approval.", LOAN, Channel.EMAIL, False) if f.rule_code == "NO_GUARANTEE"]
    assert finding.start == 0
    assert finding.matched_text == copy[finding.start : finding.end]
    assert finding.matched_text.endswith("approval")


def test_curly_apostrophes_match_straight_ones():
    assert highlights("Don’t miss out!") == [("URGENCY_NO_DATE", "Don’t miss out")]


def test_line_breaks_end_a_sentence():
    assert highlights("Rates as low as 5.99%\nAPR varies") == [("RATE_NEEDS_APR", "5.99%")]


def test_whole_words_only():
    assert highlights("Approvals guaranteed? We hurryingly guaranteed approvalness.") == []


def test_same_words_are_flagged_once_per_rule():
    assert highlights("Guaranteed approval guaranteed.") == [("NO_GUARANTEE", "Guaranteed approval")]


def test_findings_are_in_reading_order_with_whole_copy_first():
    findings = run_rules("Act now! Rates as low as 5.99%. Guaranteed approval.", LOAN, Channel.EMAIL, True)
    assert [f.rule_code for f in findings] == [
        "AFFILIATE_DISCLOSURE",
        "MISSING_DISCLOSURE",
        "URGENCY_NO_DATE",
        "RATE_NEEDS_APR",
        "NO_GUARANTEE",
    ]


MESSY = "﻿ACT NOW!!  Guaran​teed approval—no credit check. 5.99%​. $199 / month. You’re pre‐approved."


@pytest.mark.parametrize("product", list(Product))
@pytest.mark.parametrize("affiliate", [True, False])
def test_every_highlight_is_the_exact_original_slice(product, affiliate):
    for channel in Channel:
        for f in run_rules(MESSY, product, channel, affiliate):
            if not f.whole_copy:
                assert 0 <= f.start < f.end <= len(MESSY)
                assert MESSY[f.start : f.end] == f.matched_text


def test_findings_save_as_flags_that_the_database_accepts(session):
    """The database checks every highlight against the version's copy (a trigger); findings from
    messy copy must pass it."""
    marketer = User(name="Priya", email="priya@clearpath.example")
    session.add(marketer)
    session.flush()
    submission = Submission(title="Messy", product=LOAN, channel=Channel.EMAIL, submitted_by_id=marketer.id, launch_date="2026-12-10")
    session.add(submission)
    session.flush()
    version = SubmissionVersion(submission_id=submission.id, version_no=1, copy_text=MESSY, created_by_id=marketer.id)
    session.add(version)
    session.flush()

    findings = run_rules(MESSY, LOAN, Channel.EMAIL, True)
    for f in findings:
        session.add(
            Flag(
                version_id=version.id,
                source=FlagSource.RULE,
                rule_code=f.rule_code,
                severity=f.severity,
                title=f.title,
                explanation=f.explanation,
                suggested_fix=f.suggested_fix,
                start_pos=f.start,
                end_pos=f.end,
                matched_text=f.matched_text,
            )
        )
    session.commit()
    assert session.query(Flag).count() == len(findings) >= 6
