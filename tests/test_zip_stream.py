"""Tests for the streamed ZIP download."""

import importlib
import io
import os
import tempfile
import zipfile

import pytest
from fastapi.testclient import TestClient

AUTH = {"x-forwarded-email": "user@example.com", "x-forwarded-user": "user"}
ORIGIN = "http://testserver"


@pytest.fixture
def client_with_files():
    tmp = tempfile.mkdtemp()
    os.environ["EYESHARE_FILES_ROOT"] = tmp
    os.environ["EYESHARE_ADMIN_GROUP_IDS"] = "admin-grp"

    import app.config
    import app.main
    importlib.reload(app.config)
    importlib.reload(app.main)
    with TestClient(app.main.app) as c:
        yield c, tmp


def _write(root: str, name: str, data: bytes) -> str:
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def _open_zip(response) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(response.content))


def test_zip_contains_every_file_in_the_folder(client_with_files):
    c, root = client_with_files
    _write(root, "a.txt", b"alpha")
    _write(root, "b.txt", b"beta")

    r = c.get("/zip/", headers=AUTH)
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"

    with _open_zip(r) as zf:
        assert sorted(zf.namelist()) == ["a.txt", "b.txt"]
        assert zf.read("a.txt") == b"alpha"
        assert zf.testzip() is None


def test_response_has_no_content_length(client_with_files):
    """A buffered archive would know its size up front; a streamed one cannot."""
    c, root = client_with_files
    _write(root, "a.txt", b"alpha")

    r = c.get("/zip/", headers=AUTH)
    assert "content-length" not in {k.lower() for k in r.headers}


def test_stream_zip_yields_before_reading_everything(tmp_path):
    """The generator emits the archive piecewise instead of assembling it first."""
    from app.zipstream import CHUNK_SIZE, stream_zip

    big = tmp_path / "big.bin"
    big.write_bytes(os.urandom(8 * CHUNK_SIZE))

    stream = stream_zip([(str(big), "big.bin")])
    first = next(stream)
    # Whatever comes out first is one chunk's worth, not the whole 2 MB file.
    assert len(first) < 2 * CHUNK_SIZE

    rest = list(stream)
    assert len(rest) > 1

    with zipfile.ZipFile(io.BytesIO(first + b"".join(rest))) as zf:
        assert zf.namelist() == ["big.bin"]
        assert zf.testzip() is None


def test_zip_walks_subfolders(client_with_files):
    c, root = client_with_files
    _write(root, os.path.join("sub", "nested.txt"), b"deep")
    _write(root, "top.txt", b"top")

    r = c.get("/zip/", headers=AUTH)
    with _open_zip(r) as zf:
        assert sorted(zf.namelist()) == ["sub/nested.txt", "top.txt"]


def test_zip_selection_via_query_params(client_with_files):
    c, root = client_with_files
    _write(root, "keep.txt", b"1")
    _write(root, "skip.txt", b"2")

    r = c.get("/zip/", params={"n": ["keep.txt"]}, headers=AUTH)
    with _open_zip(r) as zf:
        assert zf.namelist() == ["keep.txt"]


def test_zip_selection_via_post_form(client_with_files):
    c, root = client_with_files
    _write(root, "one.txt", b"1")
    _write(root, "two.txt", b"2")

    r = c.post("/zip/", data={"n": ["one.txt", "two.txt"]}, headers={**AUTH, "origin": ORIGIN})
    assert r.status_code == 200
    with _open_zip(r) as zf:
        assert sorted(zf.namelist()) == ["one.txt", "two.txt"]


def test_zip_rejects_path_traversal_in_selection(client_with_files):
    c, root = client_with_files
    _write(root, "safe.txt", b"1")

    r = c.get("/zip/", params={"n": ["../../etc/passwd"]}, headers=AUTH)
    assert r.status_code == 400


def test_zip_skips_dotfiles(client_with_files):
    c, root = client_with_files
    _write(root, "visible.txt", b"1")
    _write(root, ".hidden", b"2")

    r = c.get("/zip/", headers=AUTH)
    with _open_zip(r) as zf:
        assert zf.namelist() == ["visible.txt"]


def test_zip_of_empty_folder_is_404(client_with_files):
    c, _root = client_with_files
    r = c.get("/zip/", headers=AUTH)
    assert r.status_code == 404


def test_zip_filename_follows_the_folder(client_with_files):
    c, root = client_with_files
    _write(root, os.path.join("Urlaub 2026", "img.txt"), b"1")

    r = c.get("/zip/Urlaub 2026", headers=AUTH)
    assert 'filename="Urlaub 2026.zip"' in r.headers["content-disposition"]


def test_jpg_members_are_stored_other_files_deflated(client_with_files):
    c, root = client_with_files
    _write(root, "photo.jpg", b"\xff\xd8\xff" + b"x" * 4096)
    _write(root, "notes.txt", b"y" * 4096)

    r = c.get("/zip/", headers=AUTH)
    with _open_zip(r) as zf:
        assert zf.getinfo("photo.jpg").compress_type == zipfile.ZIP_STORED
        assert zf.getinfo("notes.txt").compress_type == zipfile.ZIP_DEFLATED


def test_zip_requires_authentication(client_with_files):
    c, root = client_with_files
    _write(root, "a.txt", b"1")
    assert c.get("/zip/").status_code == 401
