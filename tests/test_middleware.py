import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    tmp = tempfile.mkdtemp()
    monkeypatch.setenv("EYESHARE_FILES_ROOT", tmp)
    monkeypatch.setenv("EYESHARE_ADMIN_GROUP_IDS", "admin-grp")
    # Reload modules so env changes take effect.
    import importlib

    import app.config
    import app.main
    importlib.reload(app.config)
    importlib.reload(app.main)
    with TestClient(app.main.app) as c:
        yield c
    os.rmdir(tmp) if not os.listdir(tmp) else None


AUTH = {"x-forwarded-email": "user@example.com", "x-forwarded-user": "user"}
ADMIN = {**AUTH, "x-forwarded-groups": "admin-grp"}


def test_healthz_open(client):
    assert client.get("/healthz").status_code == 200


def test_proxy_bypass_blocked(client):
    # No auth headers → 401 from ProxyAuthMiddleware
    assert client.get("/browse/").status_code == 401


def test_browse_requires_proxy_headers(client):
    assert client.get("/browse/", headers=AUTH).status_code == 200


def test_csrf_blocks_post_without_origin(client):
    # Authenticated but missing Origin header → CSRF rejection
    r = client.post("/api/mkdir", headers=ADMIN, json={"path": "", "name": "x"})
    assert r.status_code == 403
    assert "CSRF" in r.text


def test_csrf_blocks_cross_origin(client):
    headers = {**ADMIN, "origin": "http://evil.example", "host": "testserver"}
    r = client.post("/api/mkdir", headers=headers, json={"path": "", "name": "x"})
    assert r.status_code == 403


def test_csrf_allows_same_origin(client):
    headers = {**ADMIN, "origin": "http://testserver", "host": "testserver"}
    r = client.post("/api/mkdir", headers=headers, json={"path": "", "name": "newdir"})
    assert r.status_code == 200


def test_admin_required_for_mkdir(client):
    # Authenticated but not admin
    headers = {**AUTH, "origin": "http://testserver", "host": "testserver"}
    r = client.post("/api/mkdir", headers=headers, json={"path": "", "name": "x"})
    assert r.status_code == 403


def test_svg_is_not_inlined(client, monkeypatch):
    """Stored XSS prevention: SVG must download, not render."""
    from app.config import FILES_ROOT
    svg_path = os.path.join(FILES_ROOT, "evil.svg")
    with open(svg_path, "w") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"/>')
    r = client.get("/browse/evil.svg", headers=AUTH)
    assert r.status_code == 200
    # Without an inline mime mapping, FileResponse falls back to a generic
    # type and sets Content-Disposition: attachment.
    assert r.headers.get("content-type") != "image/svg+xml"
