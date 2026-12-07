from datetime import datetime, timezone

import pytest

from pyprivacycore import RetentionAction, RetentionPolicy, RetentionRule, add_period

T0 = datetime(2026, 1, 31, tzinfo=timezone.utc)

POLICY = RetentionPolicy.from_dicts(
    [
        {"id": "default", "period": "P24M", "action": "DELETE"},
        {"id": "beh", "data_category": "behavioural", "period": "P13M", "action": "anonymize"},
        {"id": "beh-eu", "data_category": "behavioural", "jurisdiction": "EU", "period": "P6M", "action": "ANONYMIZE"},
        {"id": "beh-eu-short", "data_category": "behavioural", "jurisdiction": "EU", "period": "P90D", "action": "DELETE"},
    ]
)


def ev(category, jurisdiction, now, **kw):
    return POLICY.evaluate(data_category=category, purpose="analytics", jurisdiction=jurisdiction, created_at=T0, now=now, **kw)


def test_period_arithmetic_clamps_month_end():
    assert add_period(T0, "P1M") == datetime(2026, 2, 28, tzinfo=timezone.utc)
    assert add_period(T0, "P1Y2W") == datetime(2027, 2, 14, tzinfo=timezone.utc)


def test_most_specific_then_shortest_rule_wins():
    d = ev("behavioural", "EU", datetime(2026, 3, 1, tzinfo=timezone.utc))
    assert (d.action, d.rule_id) == (RetentionAction.RETAIN, "beh-eu-short")
    d = ev("behavioural", "EU", datetime(2026, 5, 1, tzinfo=timezone.utc))
    assert (d.action, d.reason) == (RetentionAction.DELETE, "period_elapsed")
    d = ev("behavioural", "US", datetime(2027, 3, 1, tzinfo=timezone.utc))
    assert (d.action, d.rule_id) == (RetentionAction.ANONYMIZE, "beh")


def test_wildcard_fallback_and_review():
    assert ev("contact", "EU", datetime(2028, 2, 1, tzinfo=timezone.utc)).action == RetentionAction.DELETE
    empty = RetentionPolicy()
    d = empty.evaluate(data_category="x", purpose="y", jurisdiction="EU", created_at=T0)
    assert (d.action, d.reason) == (RetentionAction.REVIEW, "no_matching_rule")


def test_legal_hold_restricts():
    d = ev("behavioural", "EU", datetime(2030, 1, 1, tzinfo=timezone.utc), legal_hold=True)
    assert (d.action, d.reason) == (RetentionAction.RESTRICT, "legal_hold")


def test_invalid_rules_rejected():
    with pytest.raises(ValueError):
        RetentionRule("x", "30 days", RetentionAction.DELETE)
    with pytest.raises(ValueError):
        RetentionRule("x", "P30D", RetentionAction.RETAIN)
