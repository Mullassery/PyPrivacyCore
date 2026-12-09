"""Personal-data breach records (decision support only).

The tool records facts and computes the Art. 33 72-hour reference point
from when the controller became aware. Whether a breach is notifiable to
the supervisory authority (Art. 33) or to data subjects (Art. 34) is a
controller decision; ``notify_authority`` stays ``None`` until a person
records that decision with a rationale.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone

ART33_WINDOW = timedelta(hours=72)

STATUSES = ("detected", "contained", "assessed", "notified", "closed")


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


@dataclass
class Incident:
    incident_id: str
    detected_at: datetime
    aware_at: datetime
    description: str
    systems: list[str] = field(default_factory=list)
    data_categories: list[str] = field(default_factory=list)
    approx_subjects: int | None = None
    status: str = "detected"
    notify_authority: bool | None = None
    notify_subjects: bool | None = None
    decision_rationale: str | None = None
    decided_by: str | None = None
    timeline: list[dict] = field(default_factory=list)
    approx_records: int | None = None
    consequences: str | None = None
    measures: str | None = None
    dpo_contact: str | None = None
    authority_notified_at: datetime | None = None
    authority_reference: str | None = None
    subjects_notified_at: datetime | None = None

    @property
    def authority_deadline(self) -> datetime:
        return self.aware_at + ART33_WINDOW

    def hours_remaining(self, now: datetime | None = None) -> float:
        now = now or datetime.now(timezone.utc)
        return (self.authority_deadline - now).total_seconds() / 3600

    def log(self, event: str, at: datetime | None = None) -> None:
        self.timeline.append({"at": _iso(at or datetime.now(timezone.utc)), "event": event})

    def set_status(self, status: str, at: datetime | None = None) -> None:
        if status not in STATUSES:
            raise ValueError(f"unknown status {status!r}")
        self.status = status
        self.log(f"status:{status}", at)

    def record_decision(self, *, notify_authority: bool, notify_subjects: bool, rationale: str, decided_by: str, at: datetime | None = None) -> None:
        if not rationale.strip() or not decided_by.strip():
            raise ValueError("a notification decision needs a rationale and who made it")
        self.notify_authority = notify_authority
        self.notify_subjects = notify_subjects
        self.decision_rationale = rationale
        self.decided_by = decided_by
        self.log(f"decision:authority={notify_authority},subjects={notify_subjects}", at)

    def record_notification(self, *, to: str, at: datetime | None = None, reference: str | None = None) -> None:
        """Record that the authority or the data subjects were notified."""
        at = at or datetime.now(timezone.utc)
        if to == "authority":
            self.authority_notified_at = at
            self.authority_reference = reference
        elif to == "subjects":
            self.subjects_notified_at = at
        else:
            raise ValueError("to must be 'authority' or 'subjects'")
        self.log(f"notified:{to}", at)

    def overdue(self, now: datetime | None = None) -> bool:
        """Past the 72h reference point with no decision, or with a decision
        to notify the authority that has not been recorded as sent."""
        if self.status == "closed" or self.hours_remaining(now) >= 0:
            return False
        if self.notify_authority is None:
            return True
        return bool(self.notify_authority) and self.authority_notified_at is None

    def warnings(self, now: datetime | None = None) -> list[str]:
        out = []
        hours = self.hours_remaining(now)
        if self.notify_authority is None:
            if hours < 0:
                out.append(f"no notification decision recorded and the 72h reference point passed {-hours:.0f}h ago; Art. 33(1) requires reasons for delay")
            elif hours < 24:
                out.append(f"no notification decision recorded; {hours:.0f}h left of the 72h reference point")
        elif self.notify_authority and self.authority_notified_at is None:
            if hours < 0:
                out.append(f"authority notification decided but not recorded as sent; the 72h reference point passed {-hours:.0f}h ago")
            else:
                out.append(f"authority notification decided but not recorded as sent; {hours:.0f}h left")
        if self.notify_subjects and self.subjects_notified_at is None:
            out.append("notification of data subjects decided but not recorded as sent (Art. 34: without undue delay)")
        return out

    @classmethod
    def from_dict(cls, data: dict) -> Incident:
        def ts(value):
            if value in (None, ""):
                return None
            if isinstance(value, datetime):
                return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))

        known = {f for f in cls.__dataclass_fields__}
        values = {k: v for k, v in data.items() if k in known}
        for key in ("detected_at", "aware_at", "authority_notified_at", "subjects_notified_at"):
            values[key] = ts(values.get(key))
        if values.get("detected_at") is None or values.get("aware_at") is None:
            raise ValueError(f"incident {data.get('incident_id')!r}: detected_at and aware_at are required")
        return cls(**values)

    def to_dict(self, now: datetime | None = None) -> dict:
        data = asdict(self)
        data["detected_at"] = _iso(self.detected_at)
        data["aware_at"] = _iso(self.aware_at)
        data["authority_notified_at"] = _iso(self.authority_notified_at)
        data["subjects_notified_at"] = _iso(self.subjects_notified_at)
        data["authority_deadline"] = _iso(self.authority_deadline)
        data["warnings"] = self.warnings(now)
        return data
