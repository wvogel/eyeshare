"""Tests for sortable column headers and pagination on /browse."""

import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient

AUTH = {"x-forwarded-email": "user@example.com", "x-forwarded-user": "user"}


@pytest.fixture
def client_with_files():
    tmp = tempfile.mkdtemp()
    os.environ["EYESHARE_FILES_ROOT"] = tmp
    os.environ["EYESHARE_ADMIN_GROUP_IDS"] = "admin-grp"
    import importlib

    import app.config
    import app.main
    importlib.reload(app.config)
    importlib.reload(app.main)
    with TestClient(app.main.app) as c:
        yield c, tmp


def _write(root: str, name: str, size: int, mtime: float | None = None) -> str:
    p = os.path.join(root, name)
    with open(p, "wb") as f:
        f.write(b"x" * size)
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def _names_in_order(html: str) -> list[str]:
    """Pull the data-name attributes out of the rendered table in document order."""
    import re
    return re.findall(r'data-name="([^"]+)"', html)


def test_default_sort_is_name_ascending(client_with_files):
    c, root = client_with_files
    _write(root, "banana.txt", 10)
    _write(root, "apple.txt", 10)
    _write(root, "cherry.txt", 10)
    r = c.get("/browse/", headers=AUTH)
    assert r.status_code == 200
    assert _names_in_order(r.text) == ["apple.txt", "banana.txt", "cherry.txt"]


def test_sort_by_size_descending(client_with_files):
    c, root = client_with_files
    _write(root, "small.txt", 10)
    _write(root, "huge.txt", 1000)
    _write(root, "medium.txt", 100)
    r = c.get("/browse/?sort=size&dir=desc", headers=AUTH)
    assert _names_in_order(r.text) == ["huge.txt", "medium.txt", "small.txt"]


def test_sort_by_modified_ascending(client_with_files):
    c, root = client_with_files
    base = time.time() - 86400
    _write(root, "newest.txt", 10, mtime=base + 100)
    _write(root, "oldest.txt", 10, mtime=base)
    _write(root, "middle.txt", 10, mtime=base + 50)
    r = c.get("/browse/?sort=modified&dir=asc", headers=AUTH)
    assert _names_in_order(r.text) == ["oldest.txt", "middle.txt", "newest.txt"]


def test_folders_always_lead_regardless_of_direction(client_with_files):
    c, root = client_with_files
    os.makedirs(os.path.join(root, "z-folder"))
    _write(root, "a-file.txt", 10)
    # Even with desc by name, folder still comes first.
    r = c.get("/browse/?sort=name&dir=desc", headers=AUTH)
    names = _names_in_order(r.text)
    assert names[0] == "z-folder"
    assert "a-file.txt" in names


def test_invalid_sort_param_falls_back_to_default(client_with_files):
    c, root = client_with_files
    _write(root, "b.txt", 10)
    _write(root, "a.txt", 10)
    r = c.get("/browse/?sort=bogus&dir=sideways", headers=AUTH)
    assert r.status_code == 200
    assert _names_in_order(r.text) == ["a.txt", "b.txt"]


def test_no_pagination_when_under_threshold(client_with_files):
    c, root = client_with_files
    for i in range(20):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/", headers=AUTH)
    assert "page-link" not in r.text
    assert len(_names_in_order(r.text)) == 20


def test_slight_overflow_stays_on_one_page(client_with_files):
    """26 or 27 entries would leave a near-empty second page — show them whole."""
    c, root = client_with_files
    for i in range(27):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/", headers=AUTH)
    assert "page-link" not in r.text
    assert len(_names_in_order(r.text)) == 27


def test_pagination_starts_at_28_entries(client_with_files):
    c, root = client_with_files
    for i in range(28):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/", headers=AUTH)
    assert "page-link" in r.text
    assert len(_names_in_order(r.text)) == 25


def test_pagination_appears_above_threshold(client_with_files):
    c, root = client_with_files
    for i in range(60):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/", headers=AUTH)
    # With 60 files and PAGE_SIZE=25, we have 3 pages and 25 rows on page 1.
    assert len(_names_in_order(r.text)) == 25
    assert "page-link" in r.text
    assert 'aria-current="page"' in r.text


def test_pagination_second_page_shows_correct_slice(client_with_files):
    c, root = client_with_files
    for i in range(60):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/?page=2", headers=AUTH)
    names = _names_in_order(r.text)
    assert names[0] == "file_25.txt"
    assert names[-1] == "file_49.txt"


def test_pagination_clamps_out_of_range_page(client_with_files):
    c, root = client_with_files
    for i in range(30):
        _write(root, f"file_{i:02d}.txt", 10)
    # Page 99 doesn't exist; should clamp to last page (page 2 with 30 files / 25).
    r = c.get("/browse/?page=99", headers=AUTH)
    assert r.status_code == 200
    names = _names_in_order(r.text)
    assert names[0] == "file_25.txt"


def test_sort_link_does_not_carry_page_number(client_with_files):
    """Switching sort should reset to page 1, not preserve the current page."""
    c, root = client_with_files
    for i in range(60):
        _write(root, f"file_{i:02d}.txt", 10)
    r = c.get("/browse/?page=2", headers=AUTH)
    # Sort header link must not contain "page=" or it would land users on a
    # non-existent page after switching the sort order.
    import re
    sort_link_pattern = re.compile(r'<a href="([^"]*)"[^>]*class="sort-link[^"]*"')
    matches = sort_link_pattern.findall(r.text)
    assert matches, "expected sortable column header links"
    for href in matches:
        assert "page=" not in href, f"sort link {href!r} must not preserve page"


def test_folder_navigation_preserves_sort(client_with_files):
    c, root = client_with_files
    os.makedirs(os.path.join(root, "subfolder"))
    r = c.get("/browse/?sort=size&dir=desc", headers=AUTH)
    # The subfolder link should carry sort + dir so the user keeps their preference.
    assert 'href="/browse/subfolder?sort=size&amp;dir=desc"' in r.text \
        or 'href="/browse/subfolder?sort=size&dir=desc"' in r.text
