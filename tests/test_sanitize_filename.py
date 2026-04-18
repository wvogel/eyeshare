import pytest
from fastapi import HTTPException

from app.helpers import sanitize_filename


def test_passes_normal_filename():
    assert sanitize_filename("report.pdf") == "report.pdf"


def test_strips_null_byte():
    assert sanitize_filename("a\0b.txt") == "ab.txt"


def test_replaces_forbidden_chars():
    assert sanitize_filename('a/b\\c:d*e?f"g<h>i|j.txt') == "a_b_c_d_e_f_g_h_i_j.txt"


def test_blocks_double_dot_traversal():
    # `/` becomes `_` first, then `..` → `_`. Either way no path-separator survives.
    out = sanitize_filename("../passwd")
    assert "/" not in out and ".." not in out
    out = sanitize_filename("a/../b")
    assert "/" not in out and ".." not in out


def test_strips_leading_dots():
    assert sanitize_filename(".env") == "env"
    # `...hidden` → `..` collapses to `_`, leftover dot stays, leading non-dot
    # char survives lstrip — important: still no traversal possible.
    out = sanitize_filename("...hidden")
    assert ".." not in out and "/" not in out


def test_collapses_whitespace():
    assert sanitize_filename("a   b\t\tc.txt") == "a b c.txt"


def test_truncates_long_name():
    name = "a" * 300 + ".txt"
    result = sanitize_filename(name)
    assert len(result) == 255


def test_rejects_empty_name():
    with pytest.raises(HTTPException) as exc:
        sanitize_filename("")
    assert exc.value.status_code == 400


def test_rejects_whitespace_only():
    with pytest.raises(HTTPException) as exc:
        sanitize_filename("   ")
    assert exc.value.status_code == 400
