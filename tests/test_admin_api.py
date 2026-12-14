import importlib
import tempfile

import pytest
from fastapi.testclient import TestClient

EMAIL = {"x-forwarded-email": "boss@example.com"}
# Super-admin (audit access) is a SEPARATE gate from the file-editing admin.
SUPERADMIN = {**EMAIL, "x-forwarded-groups": "eyeshare-users, panorama-superadmins"}
USER = {**EMAIL, "x-forwarded-groups": "eyeshare-users"}


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    files = tempfile.mkdtemp()
    monkeypatch.setenv("EYESHARE_FILES_ROOT", files)
    monkeypatch.setenv("EYESHARE_AUDIT_DB_PATH", str(tmp_path / "audit.db"))
    monkeypatch.setenv("EYESHARE_SUPERADMIN_GROUP_IDS", "panorama-superadmins")

    import app.audit
    import app.config
    import app.helpers
    import app.main
    for m in (app.config, app.audit, app.helpers, app.main):
        importlib.reload(m)
    app.audit.init_db()
    app.audit._sessions.clear()
    with TestClient(app.main.app) as c:
        yield c, app.audit


def test_non_superadmin_forbidden_and_logged(ctx):
    client, audit = ctx
    for url in ("/admin/api/events", "/admin/api/overview", "/admin/api/export?format=csv"):
        assert client.get(url, headers=USER).status_code == 403
    types = [e["event_type"] for e in audit.query_events(status="denied")["events"]]
    assert "access_denied" in types


def test_admin_events_ok(ctx):
    client, audit = ctx
    audit.log_event(event_type="upload", actor="a@x", path="f1")
    r = client.get("/admin/api/events", headers=SUPERADMIN)
    assert r.status_code == 200
    body = r.json()
    assert "events" in body and "total" in body
    assert body["total"] >= 1


def test_admin_overview_ok(ctx):
    client, audit = ctx
    audit.log_event(event_type="upload", actor="a@x")
    r = client.get("/admin/api/overview", headers=SUPERADMIN)
    assert r.status_code == 200
    body = r.json()
    for key in ("today_events", "today_actors", "total", "retention_days", "top_types"):
        assert key in body


def test_export_csv_neutralizes_formula_injection(ctx):
    import csv
    import io

    client, audit = ctx
    # A user-controlled path that Excel/LibreOffice would execute as a formula.
    audit.log_event(event_type="mkdir", actor="a@x", path="=HYPERLINK(\"http://evil\")")
    r = client.get("/admin/api/export?format=csv", headers=SUPERADMIN)
    assert r.status_code == 200
    reader = csv.reader(io.StringIO(r.text))
    rows = list(reader)
    path_idx = rows[0].index("path")
    cell = rows[1][path_idx]
    # The dangerous cell must be defused with a leading apostrophe (read as text).
    assert cell.startswith("'=HYPERLINK")


def test_export_returns_more_than_500_rows(ctx):
    client, audit = ctx
    for i in range(600):
        audit.log_event(event_type="upload", actor="a@x", path=f"f{i}")
    r = client.get("/admin/api/export?format=json", headers=SUPERADMIN)
    assert r.status_code == 200
    assert len(r.json()) == 600


def test_admin_page_ok_for_superadmin_forbidden_for_user(ctx):
    client, _ = ctx
    r = client.get("/admin", headers=SUPERADMIN)
    assert r.status_code == 200
    assert 'id="audit-app"' in r.text
    assert client.get("/admin", headers=USER).status_code == 403


def test_common_context_exposes_is_superadmin(ctx):
    from types import SimpleNamespace

    import app.helpers as helpers

    super_req = SimpleNamespace(headers={"x-forwarded-email": "b@x", "x-forwarded-groups": "panorama-superadmins"})
    user_req = SimpleNamespace(headers={"x-forwarded-email": "b@x", "x-forwarded-groups": "eyeshare-users"})
    assert helpers.common_context(super_req)["is_superadmin"] is True
    assert helpers.common_context(user_req)["is_superadmin"] is False


def test_export_csv_and_json_honor_filter(ctx):
    client, audit = ctx
    audit.log_event(event_type="upload", actor="a@x")
    audit.log_event(event_type="delete", actor="a@x")

    csv_resp = client.get("/admin/api/export?format=csv&event_type=delete", headers=SUPERADMIN)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    lines = [ln for ln in csv_resp.text.splitlines() if ln.strip()]
    assert lines[0].startswith("id,")  # header row
    assert len(lines) == 2  # header + 1 delete event

    json_resp = client.get("/admin/api/export?format=json&event_type=delete", headers=SUPERADMIN)
    assert json_resp.status_code == 200
    data = json_resp.json()
    assert isinstance(data, list)
    assert len(data) == 1 and data[0]["event_type"] == "delete"
