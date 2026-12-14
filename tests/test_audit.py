import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

import app.audit as audit


@pytest.fixture
def db(tmp_path):
    audit.init_db(str(tmp_path / "audit.db"))
    return audit


def test_log_and_query_returns_newest_first(db):
    db.log_event(event_type="upload", actor="a@x", path="f1")
    db.log_event(event_type="delete", actor="b@x", path="f2")
    res = db.query_events()
    assert res["total"] == 2
    assert [e["event_type"] for e in res["events"]] == ["delete", "upload"]


def test_timestamps_have_sub_second_precision(db):
    db.log_event(event_type="session_start", actor="a@x")
    ts = db.query_events()["events"][0]["ts"]
    # Fractional seconds must always be present (never dropped when µs == 0),
    # so events can be ordered and inspected below the second.
    frac = ts.split("+")[0].split(".")
    assert len(frac) == 2 and len(frac[1]) == 6


def test_rapid_events_keep_insertion_order_within_same_second(db):
    # Logging in and straight back out: even if both land in the same second,
    # the list must show logout above session_start (ordered by insertion id,
    # not by the second-precision timestamp).
    db.log_event(event_type="session_start", actor="a@x")
    db.log_event(event_type="logout", actor="a@x")
    assert [e["event_type"] for e in db.query_events()["events"]] == ["logout", "session_start"]


def test_filter_by_event_type(db):
    db.log_event(event_type="upload", actor="a@x")
    db.log_event(event_type="delete", actor="a@x")
    res = db.query_events(event_type="delete")
    assert res["total"] == 1
    assert res["events"][0]["event_type"] == "delete"


def test_filter_by_actor_and_path_substring(db):
    db.log_event(event_type="download", actor="a@x", path="reports/2024.pdf")
    db.log_event(event_type="download", actor="b@x", path="photos/img.jpg")
    assert db.query_events(actor="a@x")["total"] == 1
    assert db.query_events(path="reports")["total"] == 1


def test_filter_by_status(db):
    db.log_event(event_type="delete", actor="a@x", status="ok")
    db.log_event(event_type="access_denied", actor="a@x", status="denied")
    assert db.query_events(status="denied")["total"] == 1


def test_after_id_cursor(db):
    db.log_event(event_type="upload", actor="a@x")
    first = db.query_events()["events"][0]["id"]
    db.log_event(event_type="delete", actor="a@x")
    res = db.query_events(after_id=first)
    assert res["total"] == 1
    assert res["events"][0]["event_type"] == "delete"


def test_pagination(db):
    for i in range(3):
        db.log_event(event_type="upload", actor="a@x", path=f"f{i}")
    res = db.query_events(page=1, page_size=1)
    assert res["total"] == 3
    assert len(res["events"]) == 1
    assert res["page_size"] == 1


def test_detail_round_trips_as_dict(db):
    db.log_event(event_type="rename", actor="a@x", path="old", detail={"new_name": "new"})
    e = db.query_events()["events"][0]
    assert e["detail"] == {"new_name": "new"}


def test_log_event_never_raises_on_unwritable_db(monkeypatch):
    monkeypatch.setattr(audit, "DB_PATH", "/proc/does-not-exist/audit.db")
    monkeypatch.setattr(audit, "_schema_ready", False)
    # Must not raise despite the path being unwritable.
    audit.log_event(event_type="upload", actor="a@x")


def test_schema_self_heals_without_explicit_init(tmp_path, monkeypatch):
    # Simulate a startup where init_db never succeeded (e.g. the volume was not
    # yet writable): DB_PATH is set but the schema was never applied. The first
    # audit call must create the table on its own, with no restart.
    monkeypatch.setattr(audit, "DB_PATH", str(tmp_path / "audit.db"))
    monkeypatch.setattr(audit, "_schema_ready", False)

    audit.log_event(event_type="upload", actor="a@x")

    res = audit.query_events()
    assert res["total"] == 1
    assert res["events"][0]["event_type"] == "upload"


def test_prune_removes_old_entries(db, tmp_path):
    db.log_event(event_type="upload", actor="a@x")
    old_ts = (datetime.now(UTC) - timedelta(days=10)).isoformat()
    con = sqlite3.connect(str(tmp_path / "audit.db"))
    con.execute("UPDATE events SET ts = ?", (old_ts,))
    con.commit()
    con.close()
    assert db.prune(0) == 0  # keep forever
    assert db.query_events()["total"] == 1
    assert db.prune(1) == 1  # older than 1 day → removed
    assert db.query_events()["total"] == 0


def test_overview_counts_today(db):
    db.log_event(event_type="upload", actor="a@x")
    db.log_event(event_type="delete", actor="b@x")
    ov = db.overview()
    assert ov["today_events"] == 2
    assert ov["today_actors"] == 2
    assert ov["total"] == 2
    assert "retention_days" in ov
