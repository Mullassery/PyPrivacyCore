"""Retention decisions.

Periods are never hardcoded: every period comes from a rule the controller
writes. When no rule matches, the answer is REVIEW, not RETAIN, so a gap in
the schedule is visible instead of silently keeping data forever.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum


class RetentionAction(str, Enum):
    RETAIN = "RETAIN"
    DELETE = "DELETE"
    ANONYMIZE = "ANONYMIZE"
    RESTRICT = "RESTRICT"
    REVIEW = "REVIEW"


_PERIOD = re.compile(r"^P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?$")


def parse_period(text: str) -> tuple[int, int, int]:
    """Parse an ISO-8601 date period (PnYnMnWnD) into (years, months, days)."""
    m = _PERIOD.match(text or "")
    if not m or not any(m.groups()):
        raise ValueError(f"invalid ISO-8601 period {text!r}; use e.g. P30D, P6M, P2Y")
    y, mo, w, d = (int(g) if g else 0 for g in m.groups())
    return y, mo, w * 7 + d


def add_period(start: datetime, period: str) -> datetime:
    years, months, days = parse_period(period)
    month_index = start.month - 1 + months + years * 12
    year, month = start.year + month_index // 12, month_index % 12 + 1
    # clamp the day: 31 Jan + P1M -> 28/29 Feb
    for day in range(start.day, 27, -1):
        try:
            moved = start.replace(year=year, month=month, day=day)
            break
        except ValueError:
            continue
    else:
        moved = start.replace(year=year, month=month)
    return moved + timedelta(days=days)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class RetentionRule:
    """One line of the retention schedule.

    ``data_category``/``purpose``/``jurisdiction`` match exactly, or ``*``.
    After ``period`` from ``created_at`` the ``action`` applies.
    """

    id: str
    period: str
    action: RetentionAction
    data_category: str = "*"
    purpose: str = "*"
    jurisdiction: str = "*"
    reference: str | None = None

    def __post_init__(self):
        parse_period(self.period)
        if self.action in (RetentionAction.RETAIN, RetentionAction.REVIEW):
            raise ValueError(f"rule {self.id}: the action after the period must be DELETE, ANONYMIZE or RESTRICT")

    @classmethod
    def from_dict(cls, data: dict) -> RetentionRule:
        return cls(
            id=str(data["id"]),
            period=str(data["period"]),
            action=RetentionAction(str(data["action"]).upper()),
            data_category=str(data.get("data_category", "*")),
            purpose=str(data.get("purpose", "*")),
            jurisdiction=str(data.get("jurisdiction", "*")),
            reference=data.get("reference"),
        )

    def specificity(self) -> int:
        return sum(v != "*" for v in (self.data_category, self.purpose, self.jurisdiction))

    def matches(self, data_category: str, purpose: str, jurisdiction: str) -> bool:
        return all(
            rule in ("*", value)
            for rule, value in (
                (self.data_category, data_category),
                (self.purpose, purpose),
                (self.jurisdiction, jurisdiction),
            )
        )


@dataclass(frozen=True)
class RetentionDecision:
    action: RetentionAction
    reason: str
    rule_id: str | None = None
    due_at: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "action": self.action.value,
            "reason": self.reason,
            "rule_id": self.rule_id,
            "due_at": self.due_at.isoformat().replace("+00:00", "Z") if self.due_at else None,
        }


@dataclass
class RetentionPolicy:
    rules: list[RetentionRule] = field(default_factory=list)

    @classmethod
    def from_dicts(cls, rules) -> RetentionPolicy:
        return cls([RetentionRule.from_dict(r) for r in rules])

    def match(self, data_category: str, purpose: str, jurisdiction: str) -> RetentionRule | None:
        candidates = [r for r in self.rules if r.matches(data_category, purpose, jurisdiction)]
        if not candidates:
            return None
        best = max(r.specificity() for r in candidates)
        top = [r for r in candidates if r.specificity() == best]
        # Equally specific rules: the shortest period wins (keep less, not more).
        now = datetime(2000, 1, 1, tzinfo=timezone.utc)
        return min(top, key=lambda r: add_period(now, r.period))

    def evaluate(
        self,
        *,
        data_category: str,
        purpose: str,
        jurisdiction: str,
        created_at: datetime,
        now: datetime | None = None,
        legal_hold: bool = False,
    ) -> RetentionDecision:
        now = _aware(now or datetime.now(timezone.utc))
        created_at = _aware(created_at)
        if legal_hold:
            return RetentionDecision(RetentionAction.RESTRICT, "legal_hold")
        rule = self.match(data_category, purpose, jurisdiction)
        if rule is None:
            return RetentionDecision(RetentionAction.REVIEW, "no_matching_rule")
        due = add_period(created_at, rule.period)
        if now < due:
            return RetentionDecision(RetentionAction.RETAIN, "within_period", rule.id, due)
        return RetentionDecision(rule.action, "period_elapsed", rule.id, due)
