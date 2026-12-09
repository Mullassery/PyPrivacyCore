import json
from pathlib import Path

import pytest

from pyprivacycore import Registry, RegistryError

EXAMPLE = Path(__file__).parent.parent / "examples" / "registry.json"


def activity(**over):
    base = {
        "id": "a1",
        "repository": "Repo",
        "purposes": ["analytics"],
        "data_categories": ["behavioural"],
        "data_subject_categories": ["customers"],
        "legal_basis": {"type": "consent"},
        "retention": {"policy": "p"},
        "security": {"encryption_at_rest": True, "access_control": "rbac"},
    }
    base.update(over)
    return base


def rules(*acts, policies=None):
    return sorted(f.rule for f in Registry.from_dict(list(acts)).validate(policies))


def test_example_is_clean():
    reg = Registry.load(EXAMPLE)
    assert [f for f in reg.validate({"customer_profile_standard", "audience_export"}) if f.severity == "error"] == []
    assert reg.requires_consent_check() == ["advertising_audience_export"]


def test_missing_fields_raise():
    with pytest.raises(RegistryError, match="legal_basis"):
        Registry.from_dict([{"id": "x", "repository": "r", "purposes": [], "data_categories": [], "data_subject_categories": []}])


def test_core_findings():
    assert rules(activity()) == []
    assert rules(activity(retention=None)) == ["retention.missing"]
    assert rules(activity(), policies={"other"}) == ["retention.unknown_policy"]
    assert rules(activity(purposes=[])) == ["registry.no_purpose"]
    assert rules(activity(), activity()) == ["registry.duplicate_id"]
    assert rules(activity(data_categories=["health"])) == ["legal_basis.art9_missing"]
    assert rules(activity(security={})) == ["security.access_control_undeclared", "security.encryption_at_rest_undeclared"]


def test_transfers():
    assert rules(activity(international_transfers={"possible": True})) == ["transfer.destination_missing", "transfer.mechanism_missing"]
    assert rules(activity(international_transfers={"possible": True, "destination": "US", "mechanism": "scc"})) == ["transfer.tia_missing"]


def test_profiling_and_dpia():
    a = activity(profiling={"enabled": True, "automated_decision": True}, sources=["a", "b"])
    assert rules(a) == ["dpia.screening_indicates", "profiling.art22_safeguard"]
    a = activity(profiling={"enabled": True, "automated_decision": True, "human_review": "ops queue"}, dpia={"reference": "DPIA-1"}, sources=["a", "b"])
    assert rules(a) == []
    screening = Registry.from_dict([a]).dpia_screening()[0]
    assert screening["indicated"] and "automated_decision" in screening["criteria"]


def test_generated_outputs():
    reg = Registry.load(EXAMPLE)
    assert {r["activity"] for r in reg.ropa()} == {"customer_profile_management", "advertising_audience_export"}
    inv = reg.inventory()
    assert inv["online_identifier"]["repositories"] == ["PyCustomerHub", "PyReverseETL"]
    assert reg.transfer_register() == [{"activity": "advertising_audience_export", "repository": "PyReverseETL", "destination": "US", "mechanism": "adequacy", "tia_reference": None}]
    flows = reg.data_flows()
    assert flows.startswith("flowchart LR") and "n_PyTagShield" in flows and "n_Meta_Ads" in flows
    assert len(reg.processor_register()) == 2


def test_yaml_and_directory_loading(tmp_path):
    pytest.importorskip("yaml")
    (tmp_path / "a.yaml").write_text("processing_activities:\n  - id: y1\n    repository: R\n    purposes: [analytics]\n    data_categories: [behavioural]\n    data_subject_categories: [customers]\n    legal_basis: consent\n    retention: {policy: p}\n")
    (tmp_path / "b.json").write_text(json.dumps([activity(id="j1")]))
    reg = Registry.load(tmp_path)
    assert sorted(a.id for a in reg.activities) == ["j1", "y1"]


def test_placeholders_are_warnings_until_deployment():
    a = activity(
        legal_basis={"type": "legitimate_interests", "assessment_reference": "TODO(controller): LIA"},
        international_transfers={"possible": True, "destination": "TODO: per destination", "mechanism": "TODO"},
        processors=[{"name": "Hosting", "dpa_reference": "todo"}],
    )
    reg = Registry.from_dict([a])
    findings = reg.validate()
    assert {f.rule for f in findings} == {"registry.placeholder"}
    assert all(f.severity == "warning" for f in findings)
    assert len(findings) == 4
    strict = reg.validate(deployment=True)
    assert all(f.severity == "error" for f in strict) and len(strict) == 4
    # Security measures left to the deployment are placeholders too.
    a["security"] = {"encryption_at_rest": "TODO(controller): disk encryption", "access_control": "roles"}
    assert sum(f.rule == "registry.placeholder" for f in Registry.from_dict([a]).validate()) == 5
    # A real mechanism replaces the placeholder and the usual checks apply.
    a["international_transfers"] = {"possible": True, "destination": "US", "mechanism": "magic"}
    assert "transfer.mechanism_missing" in rules(a)


def test_cli_deployment_flag(tmp_path, capsys):
    from pyprivacycore.cli import main

    path = tmp_path / "processing.json"
    path.write_text(json.dumps([activity(controller="TODO(controller)")]))
    assert main(["validate", str(path)]) == 0
    assert main(["validate", "--deployment", str(path)]) == 1
