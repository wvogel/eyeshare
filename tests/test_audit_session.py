from datetime import timedelta

import pytest

import app.audit as audit


@pytest.fixture(autouse=True)
def clear_sessions():
    audit._sessions.clear()
    yield
    audit._sessions.clear()


def test_first_activity_starts_new_session():
    sid, is_new = audit.note_activity("a@x")
    assert sid
    assert is_new is True


def test_activity_within_window_keeps_session():
    sid1, _ = audit.note_activity("a@x")
    sid2, is_new = audit.note_activity("a@x")
    assert sid2 == sid1
    assert is_new is False


def test_activity_after_idle_gap_starts_new_session():
    sid1, _ = audit.note_activity("a@x")
    # Backdate the last-seen time well past the idle window.
    last_seen, _ = audit._sessions["a@x"]
    audit._sessions["a@x"] = (last_seen - timedelta(hours=2), sid1)
    sid2, is_new = audit.note_activity("a@x")
    assert sid2 != sid1
    assert is_new is True


def test_current_session_returns_active_id():
    assert audit.current_session("a@x") is None
    sid, _ = audit.note_activity("a@x")
    assert audit.current_session("a@x") == sid
