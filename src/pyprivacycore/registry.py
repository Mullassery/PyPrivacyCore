"""Processing registry: one declaration per processing activity.

Each repository keeps a file (``privacy/processing.yaml`` or ``.json``)
listing what it processes and why. From the declarations this module
derives a record of processing activities (Art. 30), a personal-data
inventory, data-flow diagrams, a retention schedule, processor and transfer
registers, and DPIA screening input.

A declaration documents processing. It does not make processing lawful,
and a clean validation run is not a compliance finding.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .classification import CATEGORIES, SPECIAL_CATEGORIES
from .errors import RegistryError
from .legal_basis import LegalBasis, check_legal_basis


def is_placeholder(value) -> bool:
    """A value left for the deploying controller: a string starting with TODO."""
    return isinstance(value, str) and value.strip().upper().startswith("TODO")


TRANSFER_MECHANISMS = {
    "adequacy": "Art. 45 adequacy decision",
    "scc": "Art. 46(2)(c) standard contractual clauses",
    "bcr": "Art. 47 binding corporate rules",
    "derogation": "Art. 49 derogation",
    "none_required": "No restricted transfer",
}

# EDPB WP248 criteria; two or more usually indicate a DPIA is needed.
DPIA_CRITERIA = {
    "evaluation_scoring": "Evaluation or scoring, including profiling",
    "automated_decision": "Automated decision-making with legal or similar effect",
    "systematic_monitoring": "Systematic monitoring",
    "sensitive_data": "Special-category or highly personal data",
    "large_scale": "Data processed on a large scale",
    "matching_combining": "Matching or combining datasets",
    "vulnerable_subjects": "Data about vulnerable subjects (children, employees, patients)",
    "innovative_technology": "Innovative use of technology",
    "prevents_rights": "Processing that prevents people exercising a right or using a service",
}


@dataclass
class Finding:
    severity: str  # error | warning | info
    rule: str
    activity: str
    message: str

    def to_dict(self) -> dict:
        return {"severity": self.severity, "rule": self.rule, "activity": self.activity, "message": self.message}


@dataclass
class ProcessingActivity:
    id: str
    repository: str
    purposes: list[str]
    data_categories: list[str]
    data_subject_categories: list[str]
    legal_basis: LegalBasis
    recipients: list[str] = field(default_factory=list)
    processors: list[dict] = field(default_factory=list)
    retention_policy: str | None = None
    international_transfers: dict = field(default_factory=dict)
    security: dict = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    destinations: list[str] = field(default_factory=list)
    dpia: dict = field(default_factory=dict)
    profiling: dict = field(default_factory=dict)
    controller: str | None = None
    description: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> ProcessingActivity:
        if not isinstance(data, dict):
            raise RegistryError("each processing activity must be an object")
        missing = [k for k in ("id", "repository", "purposes", "data_categories", "data_subject_categories", "legal_basis") if k not in data]
        if missing:
            raise RegistryError(f"activity {data.get('id', '?')}: missing {', '.join(missing)}")
        retention = data.get("retention") or {}

        def _list(key):
            value = data.get(key) or []
            if not isinstance(value, list):
                raise RegistryError(f"activity {data['id']}: {key} must be a list")
            return [str(v) for v in value] if key != "processors" else value

        try:
            basis = LegalBasis.from_dict(data["legal_basis"])
        except (TypeError, ValueError) as e:
            raise RegistryError(f"activity {data['id']}: {e}") from e
        return cls(
            id=str(data["id"]),
            repository=str(data["repository"]),
            purposes=_list("purposes"),
            data_categories=_list("data_categories"),
            data_subject_categories=_list("data_subject_categories"),
            legal_basis=basis,
            recipients=_list("recipients"),
            processors=_list("processors"),
            retention_policy=retention.get("policy") if isinstance(retention, dict) else str(retention),
            international_transfers=data.get("international_transfers") or {},
            security=data.get("security") or {},
            sources=_list("sources"),
            destinations=_list("destinations"),
            dpia=data.get("dpia") or {},
            profiling=data.get("profiling") or {},
            controller=data.get("controller"),
            description=data.get("description"),
        )

    def placeholders(self) -> list[tuple[str, str]]:
        """(field, value) pairs still left to the deploying controller."""
        found: list[tuple[str, str]] = []
        if is_placeholder(self.controller):
            found.append(("controller", self.controller))  # type: ignore[arg-type]
        if is_placeholder(self.legal_basis.assessment_reference):
            found.append(("legal_basis.assessment_reference", self.legal_basis.assessment_reference))  # type: ignore[arg-type]
        for key in ("destination", "mechanism", "tia_reference"):
            if is_placeholder(self.international_transfers.get(key)):
                found.append((f"international_transfers.{key}", self.international_transfers[key]))
        for i, proc in enumerate(self.processors):
            if isinstance(proc, dict):
                for key in ("name", "dpa_reference", "location"):
                    if is_placeholder(proc.get(key)):
                        found.append((f"processors[{i}].{key}", proc[key]))
        if is_placeholder(self.dpia.get("reference")):
            found.append(("dpia.reference", self.dpia["reference"]))
        for key, value in self.security.items():
            if is_placeholder(value):
                found.append((f"security.{key}", value))
        return found

    @property
    def special_category(self) -> bool:
        return any(c in SPECIAL_CATEGORIES for c in self.data_categories)

    def dpia_criteria(self) -> list[str]:
        hits = set(self.dpia.get("criteria") or [])
        if self.special_category:
            hits.add("sensitive_data")
        if self.profiling.get("enabled"):
            hits.add("evaluation_scoring")
        if self.profiling.get("automated_decision"):
            hits.add("automated_decision")
        if "children" in self.data_subject_categories or "children" in self.data_categories:
            hits.add("vulnerable_subjects")
        if len(self.sources) >= 2:
            hits.add("matching_combining")
        return sorted(h for h in hits if h in DPIA_CRITERIA)


@dataclass
class Registry:
    activities: list[ProcessingActivity]

    @classmethod
    def from_dict(cls, data) -> Registry:
        if isinstance(data, dict):
            data = data.get("processing_activities", data.get("activities", [data]))
        if not isinstance(data, list):
            raise RegistryError("expected a list of processing activities")
        return cls([ProcessingActivity.from_dict(a) for a in data])

    @classmethod
    def load(cls, *paths: str | Path) -> Registry:
        activities: list[ProcessingActivity] = []
        for p in paths:
            path = Path(p)
            files = sorted(path.rglob("*")) if path.is_dir() else [path]
            for f in files:
                if f.suffix not in (".json", ".yaml", ".yml"):
                    continue
                # Retention policies and targets live beside the declarations.
                if f.name.startswith("retention"):
                    continue
                activities.extend(cls.from_dict(_read(f)).activities)
        return cls(activities)

    # ---- validation -------------------------------------------------
    def validate(self, retention_policies: set[str] | None = None, *, deployment: bool = False) -> list[Finding]:
        """Check every activity. Values starting with ``TODO`` are decisions
        left to the deploying controller (a repository's declaration states
        what the software does, not who deploys it or on what basis): they
        are warnings, or errors when ``deployment`` is true."""
        out: list[Finding] = []
        seen: set[str] = set()
        for a in self.activities:
            def add(sev, rule, msg, a=a):
                out.append(Finding(sev, rule, a.id, msg))

            for where, value in a.placeholders():
                add(
                    "error" if deployment else "warning",
                    "registry.placeholder",
                    f"{where} is left to the deploying controller ({value.strip()!r})",
                )

            if a.id in seen:
                add("error", "registry.duplicate_id", f"activity id {a.id!r} declared more than once")
            seen.add(a.id)
            if not a.purposes:
                add("error", "registry.no_purpose", "at least one purpose is required (purpose limitation)")
            for c in a.data_categories:
                if c not in CATEGORIES:
                    add("warning", "registry.unknown_category", f"data category {c!r} is not in the standard taxonomy")
            for sev, rule, msg in check_legal_basis(a.legal_basis, special_category=a.special_category):
                add(sev, rule, msg)
            if not a.retention_policy:
                add("error", "retention.missing", "no retention policy declared (storage limitation)")
            elif retention_policies is not None and a.retention_policy not in retention_policies:
                add("error", "retention.unknown_policy", f"retention policy {a.retention_policy!r} is not defined")
            t = a.international_transfers
            if t.get("possible"):
                mech = t.get("mechanism")
                if not t.get("destination"):
                    add("error", "transfer.destination_missing", "a possible international transfer must name its destination")
                if is_placeholder(mech):
                    pass  # reported as registry.placeholder
                elif mech not in TRANSFER_MECHANISMS or mech == "none_required":
                    add("error", "transfer.mechanism_missing", f"a possible transfer needs a mechanism: one of {sorted(set(TRANSFER_MECHANISMS) - {'none_required'})}")
                if mech in ("scc", "bcr") and not t.get("tia_reference"):
                    add("warning", "transfer.tia_missing", "SCC/BCR transfers are normally backed by a transfer impact assessment (tia_reference)")
            sec = a.security
            for key in ("encryption_at_rest", "access_control"):
                if key not in sec:
                    add("warning", f"security.{key}_undeclared", f"security.{key} is not declared")
            for proc in a.processors:
                if not isinstance(proc, dict) or not proc.get("name"):
                    add("error", "processor.invalid", "each processor needs at least a name")
                elif not proc.get("dpa_reference"):
                    add("warning", "processor.dpa_missing", f"processor {proc['name']!r} has no Art. 28 agreement reference (dpa_reference)")
            criteria = a.dpia_criteria()
            if len(criteria) >= 2 and not a.dpia.get("reference"):
                add("warning", "dpia.screening_indicates", f"{len(criteria)} DPIA screening criteria met ({', '.join(criteria)}) and no DPIA reference is recorded")
            if a.profiling.get("automated_decision") and not a.profiling.get("human_review"):
                add("error", "profiling.art22_safeguard", "automated decisions with legal or similar effect need a human review route (Art. 22(3))")
            if a.profiling.get("enabled") and a.special_category and not a.profiling.get("special_category_allowed"):
                add("error", "profiling.special_category", "profiling uses special-category data without special_category_allowed: true")
        return out

    def check_targets(self, targets) -> list[Finding]:
        """Cross-check ``retention-targets.v1`` documents against the
        declarations: the activity exists, belongs to the same repository,
        and declares the policy the targets use."""
        out: list[Finding] = []
        by_id = {a.id: a for a in self.activities}
        for doc in targets:
            subject = doc.activity or doc.repository
            activity = by_id.get(doc.activity) if doc.activity else None
            if doc.activity and activity is None:
                out.append(Finding("error", "retention.targets_unknown_activity", subject, f"{doc.source or doc.repository}: activity {doc.activity!r} is not declared"))
                continue
            if activity is not None and activity.repository != doc.repository:
                out.append(Finding("error", "retention.targets_repository", subject, f"targets are for {doc.repository!r}, activity {activity.id!r} is {activity.repository!r}"))
            declared = {a.retention_policy for a in self.activities if a.repository == doc.repository}
            for t in doc.targets:
                if t.policy not in declared:
                    out.append(Finding("error", "retention.targets_policy", t.id, f"target uses policy {t.policy!r}; {doc.repository} declares {sorted(p for p in declared if p)}"))
        repos_with_targets = {d.repository for d in targets}
        if targets:
            for repo in sorted({a.repository for a in self.activities} - repos_with_targets):
                out.append(Finding("info", "retention.no_targets", repo, "no retention-targets file: nothing applies its retention policy automatically"))
        return out

    # ---- generated outputs ------------------------------------------
    def ropa(self) -> list[dict]:
        """Record of processing activities (Art. 30(1) fields)."""
        return [
            {
                "activity": a.id,
                "repository": a.repository,
                "controller": a.controller,
                "description": a.description,
                "purposes": a.purposes,
                "legal_basis": a.legal_basis.to_dict(),
                "data_subject_categories": a.data_subject_categories,
                "data_categories": a.data_categories,
                "recipients": a.recipients,
                "processors": [p.get("name") for p in a.processors if isinstance(p, dict)],
                "international_transfers": a.international_transfers,
                "retention_policy": a.retention_policy,
                "security": a.security,
            }
            for a in self.activities
        ]

    def inventory(self) -> dict[str, dict]:
        """Personal-data inventory: category -> repositories, purposes, activities."""
        inv: dict[str, dict] = {}
        for a in self.activities:
            for c in a.data_categories:
                e = inv.setdefault(c, {"special": c in SPECIAL_CATEGORIES, "repositories": set(), "purposes": set(), "activities": []})
                e["repositories"].add(a.repository)
                e["purposes"].update(a.purposes)
                e["activities"].append(a.id)
        return {k: {**v, "repositories": sorted(v["repositories"]), "purposes": sorted(v["purposes"])} for k, v in sorted(inv.items())}

    def data_flows(self) -> str:
        """Mermaid flowchart of sources -> repository -> destinations."""
        def node(name: str) -> str:
            return "n_" + "".join(ch if ch.isalnum() else "_" for ch in name)

        lines = ["flowchart LR"]
        edges: set[str] = set()
        for a in self.activities:
            repo = node(a.repository)
            lines.append(f'  {repo}["{a.repository}"]')
            label = ", ".join(a.data_categories[:3]) + ("…" if len(a.data_categories) > 3 else "")
            for s in a.sources:
                edges.add(f'  {node(s)}["{s}"] -->|"{label}"| {repo}')
            for d in a.destinations + a.recipients:
                edges.add(f'  {repo} -->|"{label}"| {node(d)}["{d}"]')
        return "\n".join(dict.fromkeys(lines)) + ("\n" + "\n".join(sorted(edges)) if edges else "") + "\n"

    def retention_schedule(self) -> list[dict]:
        return [{"activity": a.id, "repository": a.repository, "data_categories": a.data_categories, "retention_policy": a.retention_policy} for a in self.activities]

    def processor_register(self) -> list[dict]:
        rows = []
        for a in self.activities:
            for p in a.processors:
                if isinstance(p, dict):
                    rows.append({"processor": p.get("name"), "role": p.get("role", "processor"), "activity": a.id, "repository": a.repository, "dpa_reference": p.get("dpa_reference"), "location": p.get("location"), "subprocessor_of": p.get("subprocessor_of")})
        return rows

    def transfer_register(self) -> list[dict]:
        return [
            {"activity": a.id, "repository": a.repository, "destination": a.international_transfers.get("destination"), "mechanism": a.international_transfers.get("mechanism"), "tia_reference": a.international_transfers.get("tia_reference")}
            for a in self.activities
            if a.international_transfers.get("possible")
        ]

    def dpia_screening(self) -> list[dict]:
        out = []
        for a in self.activities:
            criteria = a.dpia_criteria()
            out.append({"activity": a.id, "repository": a.repository, "criteria": criteria, "indicated": len(criteria) >= 2, "dpia_reference": a.dpia.get("reference")})
        return out

    def requires_consent_check(self) -> list[str]:
        """Activities whose legal basis means a run-time consent check is also needed."""
        return [a.id for a in self.activities if a.legal_basis.requires_consent_check]


def _read(path: Path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError as e:  # pragma: no cover - depends on environment
        raise RegistryError(f"{path}: YAML needs the 'yaml' extra (pip install 'pyprivacycore[yaml]')") from e
    return yaml.safe_load(text)
