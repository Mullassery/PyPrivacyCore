import json
from datetime import datetime, timedelta, timezone

import pytest

from pyprivacycore import Incident
from pyprivacycore.cli import main

AWARE = datetime(2026, 12, 1, 9, tzinfo=timezone.utc)


def test_incident_deadline_and_decision():
    inc = Incident("inc-1", AWARE, AWARE, "misdirected export", systems=["PyReverseETL"])
    assert inc.authority_deadline == AWARE + timedelta(hours=72)
    assert inc.warnings(AWARE + timedelta(hours=10)) == []
    assert "h left" in inc.warnings(AWARE + timedelta(hours=60))[0]
    assert "passed" in inc.warnings(AWARE + timedelta(hours=80))[0]
    with pytest.raises(ValueError):
        inc.record_decision(notify_authority=False, notify_subjects=False, rationale=" ", decided_by="dpo")
    inc.record_decision(notify_authority=True, notify_subjects=False, rationale="identifiers exposed", decided_by="dpo", at=AWARE)
    assert "not recorded as sent" in inc.warnings(AWARE + timedelta(hours=80))[0]
    assert inc.overdue(AWARE + timedelta(hours=80))
    inc.record_notification(to="authority", at=AWARE + timedelta(hours=50), reference="DPA-1")
    assert inc.warnings(AWARE + timedelta(hours=80)) == []
    assert not inc.overdue(AWARE + timedelta(hours=80))
    assert inc.to_dict()["authority_deadline"] == "2026-12-04T09:00:00Z"


def test_cli_validate_and_outputs(capsys):
    assert main(["validate", "examples/registry.json", "--retention", "examples/retention.json"]) == 0
    assert json.loads(capsys.readouterr().out)["activities"] == 2
    assert main(["flows", "examples/registry.json"]) == 0
    assert capsys.readouterr().out.startswith("flowchart LR")
    assert main(["classify", "email", "zzz"]) == 0
    assert [c["category"] for c in json.loads(capsys.readouterr().out)] == ["direct_identifier", "unclassified"]


def test_cli_retention(capsys):
    args = ["retention", "examples/retention.json", "--policy", "customer_profile_standard", "--category", "behavioural", "--purpose", "analytics", "--created-at", "2025-01-01T00:00:00Z", "--now", "2026-12-07T00:00:00Z"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["action"] == "ANONYMIZE"


def test_cli_validate_fails_on_error(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"id": "x", "repository": "r", "purposes": ["p"], "data_categories": ["health"], "data_subject_categories": ["c"], "legal_basis": "consent"}]))
    assert main(["validate", str(bad)]) == 1
    rules = {f["rule"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert {"legal_basis.art9_missing", "retention.missing"} <= rules
