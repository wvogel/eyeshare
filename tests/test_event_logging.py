import importlib
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

# Writes (upload/mkdir/rename/delete) require the file-editing admin group in
# eyeshare, so the acting user carries it. Reads (download/zip/file_view) do not.
AUTH = {
    "x-forwarded-email": "user@example.com",
    "x-forwarded-user": "user",
    "x-forwarded-groups": "admin-grp",
}
CSRF = {"origin": "http://testserver", "host": "testserver"}


@pytest.fixture
def ctx(monkeypatch, tmp_path):
    files = tempfile.mkdtemp()
    monkeypatch.setenv("EYESHARE_FILES_ROOT", files)
    monkeypatch.setenv("EYESHARE_ADMIN_GROUP_IDS", "admin-grp")
    monkeypatch.setenv("EYESHARE_AUDIT_DB_PATH", str(tmp_path / "audit.db"))

    import app.audit
    import app.config
    import app.helpers
    import app.main
    importlib.reload(app.config)
    importlib.reload(app.audit)
    importlib.reload(app.helpers)
    importlib.reload(app.main)
    app.audit.init_db()
    app.audit._sessions.clear()

    with TestClient(app.main.app) as c:
        yield c, app.audit, files


def types_in(audit, **kw):
    return [e["event_type"] for e in audit.query_events(**kw)["events"]]


def test_upload_logs_event_and_session_start(ctx):
    client, audit, _ = ctx
    r = client.post("/api/upload", headers={**AUTH, **CSRF}, files={"f": ("note.txt", b"hi")})
    assert r.status_code == 200
    types = types_in(audit)
    assert "upload" in types
    assert "session_start" in types  # first action by a new actor


def test_mkdir_rename_delete_log_events(ctx):
    client, audit, _ = ctx
    client.post("/api/mkdir", headers={**AUTH, **CSRF}, json={"path": "", "name": "d1"})
    client.post("/api/rename", headers={**AUTH, **CSRF}, json={"path": "d1", "new_name": "d2"})
    client.request("DELETE", "/api/delete", headers={**AUTH, **CSRF}, json={"path": "d2"})
    types = types_in(audit)
    for t in ("mkdir", "rename", "delete"):
        assert t in types


def test_download_logs_download(ctx):
    client, audit, files = ctx
    with open(os.path.join(files, "doc.bin"), "wb") as f:
        f.write(b"x")
    r = client.get("/download/doc.bin", headers=AUTH)
    assert r.status_code == 200
    assert "download" in types_in(audit)


def test_zip_logs_zip_download(ctx):
    client, audit, files = ctx
    os.mkdir(os.path.join(files, "folder"))
    with open(os.path.join(files, "folder", "a.txt"), "w") as f:
        f.write("a")
    r = client.get("/zip/folder", headers=AUTH)
    assert r.status_code == 200
    assert "zip_download" in types_in(audit)


def test_inline_text_logs_file_view(ctx):
    client, audit, files = ctx
    with open(os.path.join(files, "readme.txt"), "w") as f:
        f.write("hello")
    r = client.get("/browse/readme.txt", headers=AUTH)
    assert r.status_code == 200
    assert "file_view" in types_in(audit)


def test_inline_image_logs_nothing(ctx):
    client, audit, files = ctx
    with open(os.path.join(files, "pic.jpg"), "wb") as f:
        f.write(b"\xff\xd8\xff")
    client.get("/browse/pic.jpg", headers=AUTH)
    assert "file_view" not in types_in(audit)


def test_folder_listing_logs_nothing(ctx):
    client, audit, _ = ctx
    client.get("/browse/", headers=AUTH)
    assert audit.query_events()["total"] == 0


def test_unauthenticated_request_logs_access_denied(ctx):
    client, audit, _ = ctx
    r = client.get("/browse/")
    assert r.status_code == 401
    assert "access_denied" in types_in(audit)


def test_path_escape_logs_access_denied(ctx):
    client, audit, _ = ctx
    r = client.get("/download/%2e%2e%2f%2e%2e%2fetc%2fpasswd", headers=AUTH)
    assert r.status_code == 403
    assert "access_denied" in types_in(audit, status="denied")


def test_logout_logs_and_redirects(ctx):
    client, audit, _ = ctx
    r = client.get("/logout", headers=AUTH, follow_redirects=False)
    assert r.status_code in (302, 307)
    assert "/oauth2/sign_out" in r.headers["location"]
    assert "logout" in types_in(audit)
