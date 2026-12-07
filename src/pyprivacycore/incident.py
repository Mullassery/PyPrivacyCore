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

    def warnings(self, now: datetime | None = None) -> list[str]:
        out = []
        if self.notify_authority is None:
            hours = self.hours_remaining(now)
            if hours < 0:
                out.append(f"no notification decision recorded and the 72h reference point passed {-hours:.0f}h ago; Art. 33(1) requires reasons for delay")
            elif hours < 24:
                out.append(f"no notification decision recorded; {hours:.0f}h left of the 72h reference point")
        return out

    def to_dict(self, now: datetime | None = None) -> dict:
        data = asdict(self)
        data["detected_at"] = _iso(self.detected_at)
        data["aware_at"] = _iso(self.aware_at)
        data["authority_deadline"] = _iso(self.authority_deadline)
        data["warnings"] = self.warnings(now)
        return data
