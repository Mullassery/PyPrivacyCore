"""Retention plans: turn the controller's schedule into cutoffs per store.

A repository knows what it stores; the deploying controller decides how long
to keep it. The two meet here:

- each repository ships ``privacy/retention-targets.yaml``
  (``retention-targets.v1``): the stores it can clean up, the data category
  and purpose of each, the timestamp that starts the clock, and the actions
  it supports (``DELETE``, ``ANONYMIZE``);
- the deployment writes a retention policy file (policy name -> rules, the
  format :class:`RetentionPolicy` reads);
- :func:`build_plan` resolves one rule per target and computes a cutoff:
  rows whose clock is at or before the cutoff have reached the end of their
  period. The result is a ``retention-plan.v1`` document;
- the repository applies the plan to its own data and reports counts.

The matching logic lives only here, so Python, Rust and SQL stores all
follow the same schedule. A target with no matching rule is ``REVIEW``:
nothing is deleted, and the gap is reported instead of silently keeping
data forever. A rule whose action the target does not support is an error.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .errors import PrivacyError
from .retention import RetentionAction, RetentionPolicy, _aware, add_period, parse_period

TARGETS_SCHEMA = "retention-targets.v1"
PLAN_SCHEMA = "retention-plan.v1"
APPLICABLE = (RetentionAction.DELETE, RetentionAction.ANONYMIZE)


def subtract_period(end: datetime, period: str) -> datetime:
    """Latest start time whose period has fully elapsed by ``end``.

    ``add_period(result, period) <= end`` always holds, so a plan never
    removes a row early, even across month ends (31 Mar - P1M -> 28/29 Feb).
    """
    years, months, days = parse_period(period)
    start = end - timedelta(days=days)
    month_index = start.month - 1 - months - years * 12
    year, month = start.year + month_index // 12, month_index % 12 + 1
    for day in range(start.day, 27, -1):
        try:
            start = start.replace(year=year, month=month, day=day)
            break
        except ValueError:
            continue
    else:  # pragma: no cover - day <= 28 always exists
        start = start.replace(year=year, month=month)
    while add_period(start, period) > end:
        start -= timedelta(days=1)
    return start


@dataclass(frozen=True)
class RetentionTarget:
    """One store a repository can clean up."""

    id: str
    data_category: str
    purpose: str
    clock: str
    actions: tuple[RetentionAction, ...]
    description: str | None = None
    policy: str | None = None

    @classmethod
    def from_dict(cls, data: dict, default_policy: str | None) -> RetentionTarget:
        missing = [k for k in ("id", "data_category", "purpose", "clock", "actions") if k not in data]
        if missing:
            raise PrivacyError(f"retention target {data.get('id', '?')}: missing {', '.join(missing)}")
        actions = tuple(RetentionAction(str(a).upper()) for a in data["actions"])
        bad = [a.value for a in actions if a not in APPLICABLE]
        if bad or not actions:
            raise PrivacyError(f"retention target {data['id']}: actions must be DELETE and/or ANONYMIZE, got {bad or 'none'}")
        return cls(
            id=str(data["id"]),
            data_category=str(data["data_category"]),
            purpose=str(data["purpose"]),
            clock=str(data["clock"]),
            actions=actions,
            description=data.get("description"),
            policy=data.get("policy", default_policy),
        )


@dataclass
class RetentionTargets:
    """A repository's ``retention-targets.v1`` document."""

    repository: str
    activity: str | None
    policy: str | None
    targets: list[RetentionTarget] = field(default_factory=list)
    source: str | None = None

    @classmethod
    def from_dict(cls, data: dict, source: str | None = None) -> RetentionTargets:
        if not isinstance(data, dict) or data.get("schema") != TARGETS_SCHEMA:
            raise PrivacyError(f"{source or 'retention targets'}: expected schema: {TARGETS_SCHEMA}")
        if not data.get("repository"):
            raise PrivacyError(f"{source or 'retention targets'}: repository is required")
        policy = data.get("policy")
        targets = [RetentionTarget.from_dict(t, policy) for t in data.get("targets") or []]
        ids = [t.id for t in targets]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise PrivacyError(f"{source or 'retention targets'}: duplicate target ids {dupes}")
        for t in targets:
            if not t.policy:
                raise PrivacyError(f"{source or 'retention targets'}: target {t.id} has no policy")
        return cls(str(data["repository"]), data.get("activity"), policy, targets, source)

    @classmethod
    def load(cls, path: str | Path) -> RetentionTargets:
        from .registry import _read

        return cls.from_dict(_read(Path(path)), str(path))


def find_targets(*paths: str | Path) -> list[RetentionTargets]:
    """Every ``retention-targets*.yaml|json`` under the given paths."""
    found: list[RetentionTargets] = []
    for p in paths:
        path = Path(p)
        files = sorted(path.rglob("*")) if path.is_dir() else [path]
        for f in files:
            if f.name.startswith("retention-targets") and f.suffix in (".json", ".yaml", ".yml"):
                found.append(RetentionTargets.load(f))
    return found


def load_policies(path: str | Path) -> dict[str, RetentionPolicy]:
    """A retention policy file: policy name -> list of rules."""
    from .registry import _read

    raw = _read(Path(path))
    if not isinstance(raw, dict):
        raise PrivacyError("retention file must map policy name -> list of rules")
    return {name: RetentionPolicy.from_dicts(rules or []) for name, rules in raw.items()}


def _iso(dt: datetime) -> str:
    return _aware(dt).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def build_plan(
    targets: RetentionTargets,
    policies: dict[str, RetentionPolicy],
    *,
    now: datetime | None = None,
    jurisdiction: str = "EU",
) -> dict:
    """A ``retention-plan.v1`` document for one repository.

    Each item is one target: ``DELETE``/``ANONYMIZE`` with a ``cutoff``
    (apply to rows whose clock is at or before it), or ``REVIEW`` with a
    reason when no rule decides. Raises :class:`PrivacyError` when a policy
    is missing or a rule asks for an action the target cannot do.
    """
    now = _aware(now or datetime.now(timezone.utc))
    items = []
    for t in targets.targets:
        if t.policy not in policies:
            raise PrivacyError(f"{targets.repository}: retention policy {t.policy!r} (target {t.id}) is not defined")
        rule = policies[t.policy].match(t.data_category, t.purpose, jurisdiction)
        item: dict = {"target": t.id, "policy": t.policy, "clock": t.clock}
        if rule is None:
            item.update(action=RetentionAction.REVIEW.value, reason="no_matching_rule")
        elif rule.action not in t.actions:
            raise PrivacyError(
                f"{targets.repository}: rule {rule.id} asks to {rule.action.value} target {t.id}, "
                f"which supports {[a.value for a in t.actions]}"
            )
        else:
            item.update(
                action=rule.action.value,
                rule_id=rule.id,
                period=rule.period,
                cutoff=_iso(subtract_period(now, rule.period)),
            )
            if rule.reference:
                item["reference"] = rule.reference
        items.append(item)
    return {
        "schema": PLAN_SCHEMA,
        "repository": targets.repository,
        "activity": targets.activity,
        "jurisdiction": jurisdiction,
        "generated_at": _iso(now),
        "items": items,
    }
