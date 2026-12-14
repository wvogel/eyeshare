"""Tests for the gallery/photo view on /browse."""

import importlib
import os
import tempfile

import pytest
from fastapi.testclient import TestClient

AUTH = {"x-forwarded-email": "user@example.com", "x-forwarded-user": "user"}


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


def _write(root: str, name: str) -> None:
    with open(os.path.join(root, name), "wb") as f:
        f.write(b"x" * 10)


def test_image_only_folder_defaults_to_gallery(client_with_files):
    c, root = client_with_files
    _write(root, "a.jpg")
    _write(root, "b.jpg")

    r = c.get("/browse/", headers=AUTH)
    assert 'var DEFAULT_VIEW = "gallery"' in r.text
    assert 'id="gallery-grid"' in r.text


def test_mixed_folder_defaults_to_list_but_offers_gallery(client_with_files):
    c, root = client_with_files
    _write(root, "a.jpg")
    _write(root, "notes.txt")

    r = c.get("/browse/", headers=AUTH)
    assert 'var DEFAULT_VIEW = "list"' in r.text
    assert 'id="gallery-grid"' in r.text  # toggle stays available


def test_folder_without_images_has_no_gallery(client_with_files):
    c, root = client_with_files
    _write(root, "notes.txt")

    r = c.get("/browse/", headers=AUTH)
    assert 'id="gallery-grid"' not in r.text
    assert 'id="lightbox"' not in r.text


def test_gallery_spans_all_pages(client_with_files):
    """Pagination caps the table at 25 rows; the photo show must not stop there."""
    c, root = client_with_files
    for i in range(40):
        _write(root, f"img{i:03d}.jpg")

    r = c.get("/browse/", headers=AUTH)
    assert r.text.count('class="gallery-tile"') == 40


def test_svg_is_not_treated_as_a_gallery_image(client_with_files):
    """SVG is never rendered inline (stored-XSS risk), so it stays out of the viewer."""
    c, root = client_with_files
    _write(root, "vector.svg")

    r = c.get("/browse/", headers=AUTH)
    assert 'id="gallery-grid"' not in r.text


def test_zip_buttons_are_offered(client_with_files):
    c, root = client_with_files
    _write(root, "a.jpg")

    r = c.get("/browse/", headers=AUTH)
    assert 'href="/zip/"' in r.text
    assert 'id="zip-selection-btn"' in r.text
