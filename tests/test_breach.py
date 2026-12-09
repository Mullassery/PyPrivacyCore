import http.server
import json
import threading
from datetime import datetime, timedelta, timezone

import pytest

from pyprivacycore import breach
from pyprivacycore.cli import main

pytest.importorskip("yaml")


def _run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr().out
    return code, out


def test_register_lifecycle_and_deadline_check(tmp_path, capsys):
    reg = str(tmp_path / "breaches.yaml")
    code, _ = _run(capsys, "breach", "open", reg, "--id", "inc-7", "--aware-at", "2026-12-01T09:00:00Z",
                   "--description", "export sent to the wrong CRM workspace", "--system", "PyReverseETL",
                   "--data-category", "contact", "--approx-subjects", "120")
    assert code == 0
    assert oct((tmp_path / "breaches.yaml").stat().st_mode & 0o777) == "0o600"
    with pytest.raises(SystemExit):
        main(["breach", "open", reg])  # --id and --description are required

    code, out = _run(capsys, "breach", "check", reg, "--now", "2026-12-03T09:00:00Z")
    assert code == 0 and json.loads(out)["incidents"][0]["hours_remaining"] == 24.0
    code, out = _run(capsys, "breach", "check", reg, "--now", "2026-12-04T10:00:00Z")
    assert code == 1 and json.loads(out)["overdue"] == 1

    _run(capsys, "breach", "decide", reg, "inc-7", "--notify-authority", "yes", "--notify-subjects", "no",
         "--rationale", "contact data of 120 people reached a third party", "--by", "DPO")
    _run(capsys, "breach", "update", reg, "inc-7", "--measures", "workspace purged; token rotated", "--status", "contained")
    code, out = _run(capsys, "breach", "check", reg, "--now", "2026-12-04T10:00:00Z")
    assert code == 1  # decided to notify, not yet sent
    _run(capsys, "breach", "notified", reg, "inc-7", "--to", "authority", "--at", "2026-12-03T12:00:00Z", "--reference", "DPA-2026-1")
    code, out = _run(capsys, "breach", "check", reg, "--now", "2026-12-04T10:00:00Z")
    assert code == 0 and json.loads(out)["overdue"] == 0

    stored = breach.load(reg)[0]
    assert stored.authority_reference == "DPA-2026-1" and stored.status == "contained"
    assert [e["event"] for e in stored.timeline][:2] == ["opened", "decision:authority=True,subjects=False"]


def test_draft_follows_art_33_3_and_flags_delay(tmp_path, capsys):
    reg = str(tmp_path / "b.json")
    _run(capsys, "breach", "open", reg, "--id", "inc-1", "--aware-at", "2026-12-01T09:00:00Z", "--description", "lost laptop")
    code, out = _run(capsys, "breach", "draft", reg, "inc-1")
    assert code == 0
    for heading in ("(a) Nature", "(b) Contact point", "(c) Likely consequences", "(d) Measures", "Reasons for delay"):
        assert heading in out
    assert "Not yet known" in out
    _run(capsys, "breach", "notified", reg, "inc-1", "--to", "authority", "--at", "2026-12-02T09:00:00Z")
    assert "Reasons for delay" not in _run(capsys, "breach", "draft", reg, "inc-1")[1]
    assert "72-hour" not in _run(capsys, "breach", "draft", reg, "inc-1", "--to", "subjects")[1]


def test_alert_webhook_gets_ids_and_deadlines_only(tmp_path, capsys):
    got = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.handle_request, daemon=True).start()
    reg = str(tmp_path / "b.yaml")
    _run(capsys, "breach", "open", reg, "--id", "inc-2", "--aware-at", "2026-12-01T09:00:00Z", "--description", "SECRET DETAIL")
    code, out = _run(capsys, "breach", "check", reg, "--now", "2026-12-05T00:00:00Z",
                     "--alert-webhook", f"http://127.0.0.1:{server.server_port}/hook")
    server.server_close()
    assert code == 1 and json.loads(out)["alerted"] == 1
    assert got[0]["incidents"][0]["incident_id"] == "inc-2"
    assert "SECRET" not in json.dumps(got)


def test_closed_incidents_are_not_checked():
    aware = datetime(2026, 1, 1, tzinfo=timezone.utc)
    inc = breach.Incident("x", aware, aware, "d", status="closed")
    assert breach.check([inc], aware + timedelta(days=9))["open"] == 0
