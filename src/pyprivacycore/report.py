"""One document across every repository's declarations.

``pyprivacycore report ../PyCustomerHub/privacy ../Squid-CRM/privacy ...``
collects the processing declarations, retention targets and (optionally) the
deployment's retention policies, and writes the record of processing
activities, the DPIA screening, the processor and transfer registers, the
retention schedule and every finding in one Markdown or JSON document.

The report describes what the declarations say and what is missing from
them. It is decision support for the people who own the records; it is not
legal advice and does not establish that any processing is lawful.
"""

from __future__ import annotations

from datetime import datetime, timezone

from . import __version__
from .registry import Finding, Registry
from .retention import RetentionPolicy
from .retention_plan import RetentionTargets, build_plan

_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def build_report(
    registry: Registry,
    targets: list[RetentionTargets] | None = None,
    policies: dict[str, RetentionPolicy] | None = None,
    *,
    deployment: bool = False,
    jurisdiction: str = "EU",
    now: datetime | None = None,
) -> dict:
    """Everything the Markdown report shows, as data."""
    targets = targets or []
    now = now or datetime.now(timezone.utc)
    findings: list[Finding] = registry.validate(set(policies) if policies is not None else None, deployment=deployment)
    findings += registry.check_targets(targets)
    plans = []
    if policies is not None:
        for doc in targets:
            try:
                plans.append(build_plan(doc, policies, now=now, jurisdiction=jurisdiction))
            except Exception as e:  # noqa: BLE001 - reported, not raised
                findings.append(Finding("error", "retention.plan", doc.repository, str(e)))
        for plan in plans:
            for item in plan["items"]:
                if item["action"] == "REVIEW":
                    findings.append(
                        Finding("warning", "retention.no_rule", f"{plan['repository']}:{item['target']}", f"no rule in policy {item['policy']!r} matches; nothing will be removed")
                    )
    findings.sort(key=lambda f: (_SEVERITY_ORDER.get(f.severity, 3), f.rule, f.activity))
    repositories = sorted({a.repository for a in registry.activities})
    return {
        "generated_at": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "generator": f"pyprivacycore {__version__}",
        "mode": "deployment" if deployment else "declarations",
        "jurisdiction": jurisdiction,
        "repositories": repositories,
        "summary": {
            "activities": len(registry.activities),
            "repositories": len(repositories),
            "errors": sum(f.severity == "error" for f in findings),
            "warnings": sum(f.severity == "warning" for f in findings),
            "dpia_indicated": sum(d["indicated"] for d in registry.dpia_screening()),
            "transfers": len(registry.transfer_register()),
            "retention_targets": sum(len(t.targets) for t in targets),
        },
        "findings": [f.to_dict() for f in findings],
        "ropa": registry.ropa(),
        "dpia": registry.dpia_screening(),
        "processors": registry.processor_register(),
        "transfers": registry.transfer_register(),
        "consent_checked": registry.requires_consent_check(),
        "retention": {
            "schedule": registry.retention_schedule(),
            "targets": [
                {
                    "repository": d.repository,
                    "activity": d.activity,
                    "targets": [
                        {"id": t.id, "policy": t.policy, "data_category": t.data_category, "purpose": t.purpose, "clock": t.clock, "actions": [a.value for a in t.actions], "description": t.description}
                        for t in d.targets
                    ],
                }
                for d in targets
            ],
            "plans": plans,
        },
        "flows": registry.data_flows(),
    }


def _cell(value) -> str:
    if value is None or value == "" or value == []:
        return "—"
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    if isinstance(value, dict):
        value = ", ".join(f"{k}: {v}" for k, v in value.items())
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list]) -> list[str]:
    if not rows:
        return ["_None._", ""]
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return out + [""]


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        "# Record of processing and privacy findings",
        "",
        f"Generated {report['generated_at']} by {report['generator']} from the `privacy/` declarations of "
        f"{s['repositories']} repositories ({', '.join(report['repositories']) or 'none'}). "
        f"Mode: **{report['mode']}**"
        + (" (`TODO` placeholders are errors)." if report["mode"] == "deployment" else " (`TODO` placeholders are warnings; a deployment fills them in)."),
        "",
        (
            "This document restates what the declarations say and lists what is missing from them. "
            "It is decision support for the controller and the DPO, not legal advice, "
            "and it does not establish that any processing is lawful."
        ),
        "",
        "## Summary",
        "",
    ]
    lines += _table(
        ["Activities", "Errors", "Warnings", "DPIA indicated", "International transfers", "Retention targets"],
        [[s["activities"], s["errors"], s["warnings"], s["dpia_indicated"], s["transfers"], s["retention_targets"]]],
    )
    todo: dict[str, list[str]] = {}
    other = []
    for f in report["findings"]:
        if f["rule"] == "registry.placeholder":
            todo.setdefault(f["activity"], []).append(f["message"].split(" is left to", 1)[0])
        else:
            other.append(f)
    lines += ["## Findings", ""]
    lines += _table(["Severity", "Rule", "Subject", "Message"], [[f["severity"], f"`{f['rule']}`", f["activity"], f["message"]] for f in other])
    lines += [
        "## Left to the deployment",
        "",
        (
            "Fields marked `TODO` in the repositories' declarations: who deploys the software, on what assessment, "
            "with which hosting provider, transfer mechanism and security measures. "
            "Each deployment fills them in; `--deployment` treats them as errors."
        ),
        "",
    ]
    lines += _table(["Activity", "Fields"], [[a, fields] for a, fields in sorted(todo.items())])

    lines += ["## Record of processing activities (Art. 30)", ""]
    lines += _table(
        ["Activity", "Repository", "Controller", "Purposes", "Legal basis", "Data subjects", "Data categories", "Recipients", "Processors", "Retention policy"],
        [
            [r["activity"], r["repository"], r["controller"], r["purposes"], r["legal_basis"], r["data_subject_categories"], r["data_categories"], r["recipients"], r["processors"], r["retention_policy"]]
            for r in report["ropa"]
        ],
    )
    lines += ["Security measures as declared:", ""]
    lines += _table(["Activity", "Security"], [[r["activity"], r["security"]] for r in report["ropa"]])

    lines += ["## DPIA screening (Art. 35)", "", "Two or more criteria indicate that a DPIA is likely required.", ""]
    lines += _table(
        ["Activity", "Repository", "Criteria met", "DPIA indicated", "DPIA reference"],
        [[d["activity"], d["repository"], d["criteria"], "yes" if d["indicated"] else "no", d["dpia_reference"]] for d in report["dpia"]],
    )

    lines += ["## Processors and subprocessors (Art. 28)", ""]
    lines += _table(
        ["Processor", "Role", "Activity", "Repository", "Agreement", "Location"],
        [[p["processor"], p["role"], p["activity"], p["repository"], p["dpa_reference"], p["location"]] for p in report["processors"]],
    )

    lines += ["## International transfers (Chapter V)", ""]
    lines += _table(
        ["Activity", "Repository", "Destination", "Mechanism", "TIA"],
        [[t["activity"], t["repository"], t["destination"], t["mechanism"], t["tia_reference"]] for t in report["transfers"]],
    )

    lines += ["## Consent checked at run time", "", "Activities whose legal basis is consent (or Art. 9 explicit consent); each system re-checks `consent.v1` before acting.", ""]
    lines += [f"- `{a}`" for a in report["consent_checked"]] or ["_None._"]
    lines += [""]

    ret = report["retention"]
    lines += ["## Retention (Art. 5(1)(e))", "", "Policy per activity:", ""]
    lines += _table(["Activity", "Repository", "Data categories", "Policy"], [[r["activity"], r["repository"], r["data_categories"], r["retention_policy"]] for r in ret["schedule"]])
    lines += ["Stores each repository can clean up (`retention-targets.v1`):", ""]
    lines += _table(
        ["Repository", "Target", "Policy", "Category", "Purpose", "Clock", "Actions"],
        [[d["repository"], t["id"], t["policy"], t["data_category"], t["purpose"], t["clock"], t["actions"]] for d in ret["targets"] for t in d["targets"]],
    )
    if ret["plans"]:
        lines += ["Plan for this deployment's policies (rows at or before the cutoff are due):", ""]
        lines += _table(
            ["Repository", "Target", "Action", "Rule", "Period", "Cutoff"],
            [[p["repository"], i["target"], i["action"], i.get("rule_id"), i.get("period"), i.get("cutoff") or i.get("reason")] for p in ret["plans"] for i in p["items"]],
        )
    else:
        lines += ["_No retention policy file given (`--retention`): periods are the deployment's decision, so no cutoffs are computed._", ""]

    lines += ["## Data flows", "", "```mermaid", report["flows"].rstrip(), "```", ""]
    return "\n".join(lines)
