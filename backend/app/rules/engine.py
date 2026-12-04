"""Runs the rules that apply to a piece of copy and returns findings with exact positions."""

import re
from dataclasses import dataclass

from app.models import Channel, Product, Severity
from app.rules.catalog import RULES, Kind, Rule
from app.rules.text import Normalized, normalize

# A sentence ends at . ! or ? followed by a space, or at a line break. "5.99%" stays one sentence,
# and so does "Dec. 1st": a month abbreviation's period followed by a day isn't the end of a
# sentence. Only then: "9.99% APR. Pay $199/month." is still two sentences.
DATE_ABBREVIATION = r"(?!(?<=\b(?:jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\.) \d)(?!(?<=\bsept\.) \d)"
SENTENCE_END = re.compile(rf"(?<=[.!?]){DATE_ABBREVIATION}[\"')\]]*[ \n]|\n", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    rule_code: str
    severity: Severity
    title: str
    explanation: str
    suggested_fix: str
    # Positions in the ORIGINAL copy; all three are None for a whole-copy finding.
    start: int | None
    end: int | None
    matched_text: str | None

    @property
    def whole_copy(self) -> bool:
        return self.start is None


def applicable_rules(product: Product, channel: Channel, is_affiliate: bool) -> list[Rule]:
    return [
        r
        for r in RULES
        if (r.products is None or product in r.products)
        and (r.channels is None or channel in r.channels)
        and (is_affiliate or not r.affiliate_only)
    ]


def run_rules(copy: str, product: Product, channel: Channel, is_affiliate: bool) -> list[Finding]:
    """Findings for one version of copy: whole-copy findings first, then in reading order."""
    norm = normalize(copy)
    findings: list[Finding] = []
    for rule in applicable_rules(product, channel, is_affiliate):
        if rule.kind is Kind.REQUIRED:
            if not any(p.search(norm.text) for p in rule.companions):
                findings.append(_finding(rule, None, None, None))
            continue
        for start, end in _trigger_spans(rule, norm):
            o_start, o_end = norm.original_span(start, end)
            findings.append(_finding(rule, o_start, o_end, copy[o_start:o_end]))
    return sorted(findings, key=lambda f: (not f.whole_copy, f.start or 0, f.rule_code))


def _trigger_spans(rule: Rule, norm: Normalized) -> list[tuple[int, int]]:
    """Trigger matches for one rule, without overlaps: the same words never get two flags from
    the same rule (different rules on the same words are separate flags)."""
    spans = sorted(
        {(m.start(), m.end()) for p in rule.triggers for m in p.finditer(norm.text) if m.end() > m.start()},
        key=lambda s: (s[0], -s[1]),
    )
    kept: list[tuple[int, int]] = []
    for start, end in spans:
        if kept and start < kept[-1][1]:
            continue  # overlaps a longer or earlier match of the same rule
        if rule.kind is Kind.NEEDS_COMPANION and _companion_nearby(rule, norm.text, start, end):
            continue
        kept.append((start, end))
    return kept


def _companion_nearby(rule: Rule, text: str, start: int, end: int) -> bool:
    """Is a companion (e.g. "APR" for a rate) in the same sentence as the trigger?"""
    s_start = 0
    for m in SENTENCE_END.finditer(text, 0, start):
        s_start = m.end()
    nxt = SENTENCE_END.search(text, end)
    s_end = nxt.start() if nxt else len(text)
    sentence = text[s_start:s_end]
    return any(p.search(sentence) for p in rule.companions)


def _finding(rule: Rule, start: int | None, end: int | None, matched: str | None) -> Finding:
    return Finding(
        rule_code=rule.code,
        severity=rule.severity,
        title=rule.title,
        explanation=rule.explanation,
        suggested_fix=rule.suggested_fix,
        start=start,
        end=end,
        matched_text=matched,
    )
