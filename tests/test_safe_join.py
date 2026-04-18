import os
import tempfile

import pytest
from fastapi import HTTPException

from app.helpers import safe_join


@pytest.fixture
def base_dir():
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "sub"))
        yield d


def test_safe_join_normal_path(base_dir):
    result = safe_join(base_dir, "sub")
    assert result == os.path.realpath(os.path.join(base_dir, "sub"))


def test_safe_join_empty_path_returns_base(base_dir):
    assert safe_join(base_dir, "") == os.path.realpath(base_dir)


def test_safe_join_rejects_parent_traversal(base_dir):
    with pytest.raises(HTTPException) as exc:
        safe_join(base_dir, "../etc/passwd")
    assert exc.value.status_code == 403


def test_safe_join_rejects_absolute_path(base_dir):
    with pytest.raises(HTTPException) as exc:
        safe_join(base_dir, "/etc/passwd")
    assert exc.value.status_code == 403


def test_safe_join_rejects_symlink_escape(base_dir):
    outside = tempfile.mkdtemp()
    try:
        link_path = os.path.join(base_dir, "evil")
        os.symlink(outside, link_path)
        with pytest.raises(HTTPException) as exc:
            safe_join(base_dir, "evil")
        assert exc.value.status_code == 403
    finally:
        os.rmdir(outside)


def test_safe_join_allows_nested(base_dir):
    nested = os.path.join(base_dir, "sub", "deep")
    os.makedirs(nested)
    result = safe_join(base_dir, "sub/deep")
    assert result == os.path.realpath(nested)
