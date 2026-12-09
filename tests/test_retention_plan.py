import json
from datetime import datetime, timedelta, timezone

import pytest

from pyprivacycore import (
    PrivacyError,
    Registry,
    RetentionTargets,
    add_period,
    build_plan,
    find_targets,
    load_policies,
    subtract_period,
)
from pyprivacycore.cli import main
from pyprivacycore.report import build_report, render_markdown

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

TARGETS = {
    "schema": "retention-targets.v1",
    "repository": "Squid-CRM",
    "activity": "squid_crm_records",
    "policy": "squid_crm_records",
    "targets": [
        {"id": "audience_exports", "data_category": "contact", "purpose": "crm_management", "clock": "created_at", "actions": ["DELETE"]},
        {"id": "webhook_deliveries", "data_category": "contact", "purpose": "integration", "clock": "created_at", "actions": ["DELETE"]},
    ],
}
POLICIES = {
    "squid_crm_records": [
        {"id": "exports-30d", "period": "P30D", "action": "DELETE", "purpose": "crm_management"},
    ]
}
ACTIVITY = {
    "id": "squid_crm_records",
    "repository": "Squid-CRM",
    "purposes": ["crm_management"],
    "data_categories": ["contact"],
    "data_subject_categories": ["customers"],
    "legal_basis": {"type": "contract"},
    "retention": {"policy": "squid_crm_records"},
    "security": {"encryption_at_rest": True, "access_control": "rbac"},
}


@pytest.mark.parametrize(
    "end,period",
    [
        (datetime(2026, 3, 31, tzinfo=timezone.utc), "P1M"),
        (datetime(2026, 3, 1, tzinfo=timezone.utc), "P1M"),
        (datetime(2028, 2, 29, tzinfo=timezone.utc), "P1Y"),
        (NOW, "P30D"),
        (NOW, "P2Y6M1W"),
    ],
)
def test_cutoff_never_removes_early(end, period):
    cutoff = subtract_period(end, period)
    assert add_period(cutoff, period) <= end
    # and it is the latest such day: one day later is not yet due
    assert add_period(cutoff + timedelta(days=1), period) > end


def test_plan_resolves_rules_and_reports_gaps():
    plan = build_plan(RetentionTargets.from_dict(TARGETS), load_policies_dict(POLICIES), now=NOW)
    assert plan["schema"] == "retention-plan.v1"
    first, second = plan["items"]
    assert first == {
        "target": "audience_exports",
        "policy": "squid_crm_records",
        "clock": "created_at",
        "action": "DELETE",
        "rule_id": "exports-30d",
        "period": "P30D",
        "cutoff": "2026-11-09T12:00:00Z",
    }
    assert second["action"] == "REVIEW" and second["reason"] == "no_matching_rule"


def test_unsupported_action_and_missing_policy_raise():
    policies = load_policies_dict({"squid_crm_records": [{"id": "anon", "period": "P1Y", "action": "ANONYMIZE"}]})
    with pytest.raises(PrivacyError, match="supports"):
        build_plan(RetentionTargets.from_dict(TARGETS), policies, now=NOW)
    with pytest.raises(PrivacyError, match="not defined"):
        build_plan(RetentionTargets.from_dict(TARGETS), {}, now=NOW)


def test_targets_document_is_validated():
    with pytest.raises(PrivacyError, match="schema"):
        RetentionTargets.from_dict({"repository": "x"})
    bad = dict(TARGETS, targets=[dict(TARGETS["targets"][0], actions=["RETAIN"])])
    with pytest.raises(PrivacyError, match="DELETE"):
        RetentionTargets.from_dict(bad)


def test_registry_skips_retention_files_and_cross_checks(tmp_path):
    privacy = tmp_path / "privacy"
    privacy.mkdir()
    (privacy / "processing.json").write_text(json.dumps({"processing_activities": [ACTIVITY]}))
    (privacy / "retention-targets.json").write_text(json.dumps(dict(TARGETS, policy="other")))
    reg = Registry.load(privacy)
    assert [a.id for a in reg.activities] == ["squid_crm_records"]
    findings = reg.check_targets(find_targets(privacy))
    assert {f.rule for f in findings} == {"retention.targets_policy"}


def test_report_and_cli(tmp_path, capsys):
    privacy = tmp_path / "privacy"
    privacy.mkdir()
    (privacy / "processing.json").write_text(json.dumps({"processing_activities": [ACTIVITY]}))
    (privacy / "retention-targets.json").write_text(json.dumps(TARGETS))
    policy_file = tmp_path / "retention.json"
    policy_file.write_text(json.dumps(POLICIES))

    report = build_report(Registry.load(privacy), find_targets(privacy), load_policies(policy_file), now=NOW)
    assert report["summary"]["retention_targets"] == 2
    assert any(f["rule"] == "retention.no_rule" for f in report["findings"])
    md = render_markdown(report)
    assert "# Record of processing and privacy findings" in md
    assert "| Squid-CRM | audience_exports | DELETE | exports-30d | P30D | 2026-11-09T12:00:00Z |" in md
    assert "not legal advice" in md

    out = tmp_path / "ropa.md"
    assert main(["report", str(privacy), "--retention", str(policy_file), "-o", str(out), "--now", "2026-12-09T12:00:00Z"]) == 0
    assert "DPIA screening" in out.read_text()

    assert main(["retention-plan", str(privacy / "retention-targets.json"), "--retention", str(policy_file), "--now", "2026-12-09T12:00:00Z"]) == 3
    plan = json.loads(capsys.readouterr().out)
    assert plan["items"][0]["cutoff"] == "2026-11-09T12:00:00Z"

    assert main(["validate", str(privacy)]) == 0


def load_policies_dict(raw):
    from pyprivacycore import RetentionPolicy

    return {k: RetentionPolicy.from_dicts(v) for k, v in raw.items()}
