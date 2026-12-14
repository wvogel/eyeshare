"""Audit log: a small SQLite store for who did what, when.

Design notes:
- The DB lives on its own volume, outside FILES_ROOT, so it is never reachable
  through the browse routes and survives container restarts.
- Writes are best-effort: `log_event` swallows every exception and only warns on
  stdout. A failing audit write must never break a user request.
- One SQLite connection per call (each call runs on one thread); WAL mode keeps
  readers and the single writer from blocking each other.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app import config

log = logging.getLogger("eyeshare.audit")

APP_TZ = ZoneInfo(os.getenv("TZ", "Europe/Berlin"))

# Set by init_db(); defaults to the configured path so imports before init work.
DB_PATH = config.AUDIT_DB_PATH

# True once the schema has been applied to the current DB_PATH in this process.
# Kept as a module flag so `_connect()` can retry init after a failed startup
# (e.g. the volume was not yet writable) without needing a restart.
_schema_ready = False

_COLUMNS = ("id", "ts", "actor", "event_type", "path", "detail", "status", "user_agent", "session_id")

# Upper bound for a single query/export. Keeps a huge log from building an
# unbounded response; the export path deliberately asks for this many.
MAX_PAGE_SIZE = 10000


def init_db(path: str | None = None) -> None:
    """Create the database directory, table and indexes. Idempotent."""
    global DB_PATH, _schema_ready
    if path is not None:
        DB_PATH = path
        _schema_ready = False
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with sqlite3.connect(DB_PATH) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                actor TEXT NOT NULL,
                event_type TEXT NOT NULL,
                path TEXT,
                detail TEXT,
                status TEXT NOT NULL DEFAULT 'ok',
                user_agent TEXT,
                session_id TEXT
            )
            """
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_actor ON events(actor)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)")
    _schema_ready = True


def _connect() -> sqlite3.Connection:
    """Open the audit DB, making sure the schema exists first.

    `init_db()` runs once at startup, but it can fail there — most often the
    volume is not yet writable (wrong ownership on a freshly bind-mounted
    directory). When that happens the `events` table is never created and every
    later `sqlite3.connect()` either fails to open the file or finds no table.

    So we (re)apply the schema lazily and retry it until it sticks: once the
    directory becomes writable the next audit call heals the log on its own, no
    restart needed. Callers already run on one thread each; a racing double
    CREATE is harmless (everything is IF NOT EXISTS).
    """
    if not _schema_ready:
        init_db()
    return sqlite3.connect(DB_PATH)


def log_event(
    *,
    event_type: str,
    actor: str,
    path: str | None = None,
    detail: dict | None = None,
    status: str = "ok",
    user_agent: str | None = None,
    session_id: str | None = None,
) -> None:
    """Append one event. Best-effort: never raises."""
    try:
        with _connect() as con:
            con.execute(
                "INSERT INTO events (ts, actor, event_type, path, detail, status, user_agent, session_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    # Always keep microseconds (isoformat() drops them when µs==0)
                    # so rapid events stay orderable and distinguishable below the
                    # second. The list itself is ordered by insertion id, which is
                    # exact regardless of timestamp precision.
                    datetime.now(UTC).isoformat(timespec="microseconds"),
                    actor or "-",
                    event_type,
                    path,
                    json.dumps(detail, ensure_ascii=False) if detail is not None else None,
                    status,
                    (user_agent or "")[:300] or None,
                    session_id,
                ),
            )
    except Exception:  # noqa: BLE001 — audit logging must never break a request
        log.warning("audit log_event failed (%s by %s)", event_type, actor, exc_info=True)


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = {k: row[k] for k in _COLUMNS}
    if d["detail"]:
        try:
            d["detail"] = json.loads(d["detail"])
        except (ValueError, TypeError):
            pass
    return d


def query_events(
    *,
    event_type: str | None = None,
    actor: str | None = None,
    path: str | None = None,
    status: str | None = None,
    ts_from: str | None = None,
    ts_to: str | None = None,
    after_id: int | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    """Return matching events (newest first) plus the total before pagination."""
    where: list[str] = []
    params: list[object] = []
    if event_type:
        where.append("event_type = ?")
        params.append(event_type)
    if actor:
        where.append("actor = ?")
        params.append(actor)
    if path:
        where.append("path LIKE ?")
        params.append(f"%{path}%")
    if status:
        where.append("status = ?")
        params.append(status)
    if ts_from:
        where.append("ts >= ?")
        params.append(ts_from)
    if ts_to:
        where.append("ts <= ?")
        params.append(ts_to)
    if after_id is not None:
        where.append("id > ?")
        params.append(after_id)
    # `clause` is assembled only from fixed column fragments above; every user
    # value is bound via `params`. The f-strings below are safe (S608 noqa).
    clause = (" WHERE " + " AND ".join(where)) if where else ""

    page = max(1, page)
    page_size = max(1, min(page_size, MAX_PAGE_SIZE))
    offset = (page - 1) * page_size

    try:
        with _connect() as con:
            con.row_factory = sqlite3.Row
            total = con.execute(f"SELECT COUNT(*) FROM events{clause}", params).fetchone()[0]  # noqa: S608  # nosec B608
            rows = con.execute(
                f"SELECT * FROM events{clause} ORDER BY id DESC LIMIT ? OFFSET ?",  # noqa: S608  # nosec B608
                [*params, page_size, offset],
            ).fetchall()
    except Exception:  # noqa: BLE001
        log.warning("audit query_events failed", exc_info=True)
        return {"events": [], "total": 0, "page": page, "page_size": page_size}

    return {
        "events": [_row_to_dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def prune(retention_days: int | None = None) -> int:
    """Delete entries older than retention_days. 0/None → keep forever."""
    days = config.AUDIT_RETENTION_DAYS if retention_days is None else retention_days
    if not days or days <= 0:
        return 0
    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    try:
        with _connect() as con:
            cur = con.execute("DELETE FROM events WHERE ts < ?", (cutoff,))
            return cur.rowcount
    except Exception:  # noqa: BLE001
        log.warning("audit prune failed", exc_info=True)
        return 0


def overview() -> dict:
    """Small dashboard figures for the admin area."""
    start_of_today = datetime.now(APP_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    today_iso = start_of_today.astimezone(UTC).isoformat()
    try:
        with _connect() as con:
            today_events = con.execute("SELECT COUNT(*) FROM events WHERE ts >= ?", (today_iso,)).fetchone()[0]
            today_actors = con.execute(
                "SELECT COUNT(DISTINCT actor) FROM events WHERE ts >= ?", (today_iso,)
            ).fetchone()[0]
            total = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            top_types = con.execute(
                "SELECT event_type, COUNT(*) c FROM events GROUP BY event_type ORDER BY c DESC LIMIT 8"
            ).fetchall()
    except Exception:  # noqa: BLE001
        log.warning("audit overview failed", exc_info=True)
        return {
            "today_events": 0,
            "today_actors": 0,
            "total": 0,
            "db_bytes": 0,
            "top_types": [],
            "retention_days": config.AUDIT_RETENTION_DAYS,
        }

    try:
        db_bytes = os.path.getsize(DB_PATH)
    except OSError:
        db_bytes = 0

    return {
        "today_events": today_events,
        "today_actors": today_actors,
        "total": total,
        "db_bytes": db_bytes,
        "top_types": [[t, c] for t, c in top_types],
        "retention_days": config.AUDIT_RETENTION_DAYS,
    }


def new_session_id() -> str:
    return uuid.uuid4().hex


# ── Session heuristic ─────────────────────────────────────────────────────────
# The app never sees a real login (the proxy handles auth), so we approximate a
# "session start" from activity: a user's first event, or the first after an
# idle gap, opens a new session. Last-seen state is kept in memory — this is
# sound only with a SINGLE worker process (uvicorn is started without --workers;
# see the Dockerfile). More than one worker would duplicate session_start events.
_sessions: dict[str, tuple[datetime, str]] = {}


def note_activity(actor: str) -> tuple[str, bool]:
    """Register activity for `actor`. Returns (session_id, is_new_session).

    `is_new_session` is True on the actor's first activity or after an idle gap
    longer than SESSION_IDLE_MINUTES — the caller then logs a `session_start`.
    """
    now = datetime.now(UTC)
    gap = timedelta(minutes=config.SESSION_IDLE_MINUTES)
    prev = _sessions.get(actor)
    if prev is not None and (now - prev[0]) <= gap:
        _sessions[actor] = (now, prev[1])
        return prev[1], False
    sid = new_session_id()
    _sessions[actor] = (now, sid)
    return sid, True


def current_session(actor: str) -> str | None:
    entry = _sessions.get(actor)
    return entry[1] if entry else None
