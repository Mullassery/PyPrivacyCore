"""pyprivacycore command line."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .classification import classify_fields
from .errors import PrivacyError
from .registry import Registry
from .retention import RetentionPolicy
from .retention_plan import RetentionTargets, build_plan, find_targets, load_policies


def _dump(data) -> None:
    json.dump(data, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")


def _policies(path: str | None) -> dict[str, RetentionPolicy] | None:
    if not path:
        return None
    return load_policies(path)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="pyprivacycore", description="Processing registry, classification and retention checks. Not legal advice.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate processing declarations; exit 1 on any error")
    v.add_argument("paths", nargs="+")
    v.add_argument("--retention", help="retention policy file; checks that referenced policies exist")
    v.add_argument(
        "--deployment",
        action="store_true",
        help="treat TODO placeholders (decisions left to the deploying controller) as errors",
    )

    rep = sub.add_parser("report", help="one document across repositories: RoPA, DPIA screening, registers, retention, findings")
    rep.add_argument("paths", nargs="+", help="privacy/ directories (or files) of one or more repositories")
    rep.add_argument("--retention", help="the deployment's retention policy file; adds cutoffs per store")
    rep.add_argument("--deployment", action="store_true", help="treat TODO placeholders as errors")
    rep.add_argument("--jurisdiction", default="EU")
    rep.add_argument("--format", choices=("markdown", "json"), default="markdown")
    rep.add_argument("--output", "-o", help="write to this file instead of stdout")
    rep.add_argument("--now", help=argparse.SUPPRESS)

    rp = sub.add_parser("retention-plan", help="retention-plan.v1 for one repository's retention targets")
    rp.add_argument("targets", help="the repository's retention-targets.yaml")
    rp.add_argument("--retention", required=True, help="the deployment's retention policy file")
    rp.add_argument("--jurisdiction", default="EU")
    rp.add_argument("--now", help="plan as of this time (ISO 8601); default now")

    for name, help_ in (
        ("ropa", "record of processing activities (Art. 30)"),
        ("inventory", "personal-data inventory by category"),
        ("flows", "data-flow diagram (Mermaid)"),
        ("processors", "processor and subprocessor register"),
        ("transfers", "international transfer register"),
        ("dpia", "DPIA screening per activity"),
        ("schedule", "retention schedule per activity"),
    ):
        s = sub.add_parser(name, help=help_)
        s.add_argument("paths", nargs="+")

    b = sub.add_parser("breach", help="breach register: record, decide, notify, draft and check deadlines (Art. 33/34)")
    bs = b.add_subparsers(dest="breach_cmd", required=True)
    bo = bs.add_parser("open", help="record a new breach")
    bo.add_argument("register")
    bo.add_argument("--id", required=True)
    bo.add_argument("--aware-at", help="when the controller became aware (ISO 8601); default now")
    bo.add_argument("--detected-at", help="default: --aware-at")
    bo.add_argument("--description", required=True, help="what happened; do not include personal data")
    bo.add_argument("--system", action="append", default=[], dest="systems")
    bo.add_argument("--data-category", action="append", default=[], dest="data_categories")
    bo.add_argument("--approx-subjects", type=int)
    bo.add_argument("--approx-records", type=int)
    bu = bs.add_parser("update", help="add or correct facts, or change status")
    bu.add_argument("register")
    bu.add_argument("id")
    bu.add_argument("--status", choices=("detected", "contained", "assessed", "notified", "closed"))
    for flag in ("consequences", "measures", "dpo-contact", "description"):
        bu.add_argument(f"--{flag}")
    bu.add_argument("--approx-subjects", type=int)
    bu.add_argument("--approx-records", type=int)
    bd = bs.add_parser("decide", help="record the controller's notification decision")
    bd.add_argument("register")
    bd.add_argument("id")
    bd.add_argument("--notify-authority", choices=("yes", "no"), required=True)
    bd.add_argument("--notify-subjects", choices=("yes", "no"), required=True)
    bd.add_argument("--rationale", required=True)
    bd.add_argument("--by", required=True, help="who decided (role)")
    bn = bs.add_parser("notified", help="record that a notification was sent")
    bn.add_argument("register")
    bn.add_argument("id")
    bn.add_argument("--to", choices=("authority", "subjects"), required=True)
    bn.add_argument("--at", help="ISO 8601; default now")
    bn.add_argument("--reference", help="the authority's case reference")
    bdr = bs.add_parser("draft", help="notification text from the recorded facts (Markdown)")
    bdr.add_argument("register")
    bdr.add_argument("id")
    bdr.add_argument("--to", choices=("authority", "subjects"), default="authority")
    bdr.add_argument("--controller")
    bl = bs.add_parser("list", help="all incidents with deadlines and warnings")
    bl.add_argument("register")
    bc = bs.add_parser("check", help="exit 1 if any open breach is past its 72h reference point unhandled")
    bc.add_argument("register")
    bc.add_argument("--alert-webhook", help="POST incidents needing attention here (ids and deadlines only)")
    bc.add_argument("--now", help=argparse.SUPPRESS)

    c = sub.add_parser("classify", help="classify field names")
    c.add_argument("fields", nargs="+")

    r = sub.add_parser("retention", help="evaluate one retention decision")
    r.add_argument("policy_file")
    r.add_argument("--policy", required=True)
    r.add_argument("--category", required=True)
    r.add_argument("--purpose", required=True)
    r.add_argument("--jurisdiction", default="EU")
    r.add_argument("--created-at", required=True)
    r.add_argument("--now")
    r.add_argument("--legal-hold", action="store_true")

    args = p.parse_args(argv)
    try:
        if args.cmd == "breach":
            return _breach(args)
        if args.cmd == "classify":
            _dump([c.to_dict() for c in classify_fields(args.fields)])
            return 0
        if args.cmd == "retention":
            policies = _policies(args.policy_file) or {}
            if args.policy not in policies:
                raise PrivacyError(f"policy {args.policy!r} not in {args.policy_file}")
            parse = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
            decision = policies[args.policy].evaluate(
                data_category=args.category,
                purpose=args.purpose,
                jurisdiction=args.jurisdiction,
                created_at=parse(args.created_at),
                now=parse(args.now) if args.now else datetime.now(timezone.utc),
                legal_hold=args.legal_hold,
            )
            _dump(decision.to_dict())
            return 0
        if args.cmd == "retention-plan":
            parse = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
            plan = build_plan(
                RetentionTargets.load(args.targets),
                load_policies(args.retention),
                now=parse(args.now) if args.now else None,
                jurisdiction=args.jurisdiction,
            )
            _dump(plan)
            return 0 if all(i["action"] != "REVIEW" for i in plan["items"]) else 3
        registry = Registry.load(*args.paths)
        if args.cmd == "report":
            from .report import build_report, render_markdown

            parse = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
            report = build_report(
                registry,
                find_targets(*args.paths),
                _policies(args.retention),
                deployment=args.deployment,
                jurisdiction=args.jurisdiction,
                now=parse(args.now) if args.now else None,
            )
            text = render_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2, default=str) + "\n"
            if args.output:
                Path(args.output).write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
            return 1 if report["summary"]["errors"] else 0
        if args.cmd == "validate":
            policies = _policies(args.retention)
            findings = registry.validate(set(policies) if policies is not None else None, deployment=args.deployment)
            findings += registry.check_targets(find_targets(*args.paths))
            _dump({"activities": len(registry.activities), "findings": [f.to_dict() for f in findings]})
            return 1 if any(f.severity == "error" for f in findings) else 0
        if args.cmd == "flows":
            sys.stdout.write(registry.data_flows())
            return 0
        _dump(
            {
                "ropa": registry.ropa,
                "inventory": registry.inventory,
                "processors": registry.processor_register,
                "transfers": registry.transfer_register,
                "dpia": registry.dpia_screening,
                "schedule": registry.retention_schedule,
            }[args.cmd]()
        )
        return 0
    except (PrivacyError, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _breach(args) -> int:
    from . import breach
    from .incident import Incident

    incidents = breach.load(args.register)
    if args.breach_cmd == "open":
        if any(i.incident_id == args.id for i in incidents):
            raise ValueError(f"incident {args.id!r} already exists")
        aware = _ts(args.aware_at) or datetime.now(timezone.utc)
        incident = Incident(
            args.id,
            _ts(args.detected_at) or aware,
            aware,
            args.description,
            systems=args.systems,
            data_categories=args.data_categories,
            approx_subjects=args.approx_subjects,
            approx_records=args.approx_records,
        )
        incident.log("opened")
        incidents.append(incident)
        breach.save(args.register, incidents)
        _dump(incident.to_dict())
        return 0
    if args.breach_cmd in ("list", "check"):
        report = breach.check(incidents, _ts(getattr(args, "now", None)))
        if args.breach_cmd == "list":
            _dump([i.to_dict() for i in incidents])
            return 0
        if args.alert_webhook:
            report["alerted"] = breach.alert(args.alert_webhook, report)
        _dump(report)
        return 1 if report["overdue"] else 0
    incident = breach.find(incidents, args.id)
    if args.breach_cmd == "draft":
        sys.stdout.write(breach.draft(incident, args.to, args.controller))
        return 0
    if args.breach_cmd == "update":
        for attr in ("consequences", "measures", "dpo_contact", "description", "approx_subjects", "approx_records"):
            value = getattr(args, attr)
            if value is not None:
                setattr(incident, attr, value)
                incident.log(f"updated:{attr}")
        if args.status:
            incident.set_status(args.status)
    elif args.breach_cmd == "decide":
        incident.record_decision(
            notify_authority=args.notify_authority == "yes",
            notify_subjects=args.notify_subjects == "yes",
            rationale=args.rationale,
            decided_by=args.by,
        )
    elif args.breach_cmd == "notified":
        incident.record_notification(to=args.to, at=_ts(args.at), reference=args.reference)
    breach.save(args.register, incidents)
    _dump(incident.to_dict())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
