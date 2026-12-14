from __future__ import annotations

import asyncio
import csv
import functools
import io
import json
import logging
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware

from app import audit
from app.config import APP_TITLE, CACHE_BUSTER, FILES_ROOT, LOGOUT_URL, MAX_UPLOAD_BYTES
from app.helpers import (
    attachment_disposition,
    can_inline,
    common_context,
    format_size,
    get_email,
    get_icon_class,
    get_mime_type,
    is_admin,
    is_image,
    is_superadmin,
    safe_join,
    sanitize_filename,
)
from app.i18n import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    get_language,
    get_translations,
    set_language,
    t,
)
from app.zipstream import stream_zip

APP_TZ = ZoneInfo(os.getenv("TZ", "Europe/Berlin"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("eyeshare")


def record(
    request: Request, event_type: str, *, path: str | None = None, detail: dict | None = None, status: str = "ok"
) -> None:
    """Write one audit event for this request (best-effort, synchronous).

    Opens a `session_start` first when the actor's session is new or resumed
    after an idle gap. Safe to call from sync endpoints (they already run in a
    threadpool); async endpoints wrap it with `arecord` to stay off the loop.
    """
    actor = get_email(request) or "-"
    ua = request.headers.get("user-agent")
    sid, is_new = audit.note_activity(actor)
    if is_new:
        audit.log_event(event_type="session_start", actor=actor, status="ok", user_agent=ua, session_id=sid)
    audit.log_event(
        event_type=event_type, actor=actor, path=path or None, detail=detail, status=status,
        user_agent=ua, session_id=sid,
    )


async def arecord(
    request: Request, event_type: str, *, path: str | None = None, detail: dict | None = None, status: str = "ok"
) -> None:
    """Async wrapper: run `record` in a threadpool so SQLite I/O never blocks the loop."""
    await run_in_threadpool(functools.partial(record, request, event_type, path=path, detail=detail, status=status))


async def _audit_prune_loop():
    """Prune the audit log once a day. Single-worker assumption (see note below);
    with multiple workers each would run its own loop."""
    while True:
        await asyncio.sleep(24 * 60 * 60)
        removed = await run_in_threadpool(audit.prune)
        if removed:
            log.info("Pruned %d audit entries past retention", removed)


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(FILES_ROOT, exist_ok=True)

    # The audit log lives on its own volume; set it up and prune on startup. The
    # in-memory session heuristic and this prune loop assume ONE worker process
    # (the Dockerfile starts uvicorn without --workers). With more workers you'd
    # get duplicate session_start events and several prune loops.
    try:
        audit.init_db()
        removed = audit.prune()
        log.info("Audit log ready at %s (pruned %d on startup)", audit.DB_PATH, removed)
    except Exception:
        log.warning("Audit log init failed — events will not be recorded", exc_info=True)
    prune_task = asyncio.create_task(_audit_prune_loop())
    try:
        yield
    finally:
        prune_task.cancel()


class LanguageMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        lang = request.cookies.get("eyeshare-lang", DEFAULT_LANGUAGE)
        if lang not in SUPPORTED_LANGUAGES:
            lang = DEFAULT_LANGUAGE
        set_language(lang)
        return await call_next(request)


class ProxyAuthMiddleware(BaseHTTPMiddleware):
    """Defense-in-depth: refuse requests that don't carry oauth2-proxy headers.

    The app trusts X-Forwarded-* headers for identity. This is only sound when
    the app is reachable exclusively via oauth2-proxy. If those headers are
    absent on a non-bypass route, the request likely bypassed the proxy.
    """

    # Public branding assets and the PWA manifest must reach iOS/Android during
    # "Add to Home Screen" without an authenticated session — those flows fetch
    # icons in a context that may not carry cookies. Contains no user data.
    # oauth2-proxy must also be configured with matching SKIP_AUTH rules.
    BYPASS_PATHS = ("/healthz", "/static", "/manifest.webmanifest")

    async def dispatch(self, request: Request, call_next):
        if not any(request.url.path == p or request.url.path.startswith(p + "/") for p in self.BYPASS_PATHS):
            email = request.headers.get("x-forwarded-email") or request.headers.get("x-auth-request-email")
            user = request.headers.get("x-forwarded-user")
            if not email and not user:
                log.warning(
                    "Request without auth headers — possible proxy bypass: %s %s",
                    request.method,
                    request.url.path,
                )
                await run_in_threadpool(
                    functools.partial(
                        audit.log_event,
                        event_type="access_denied",
                        actor="-",
                        path=request.url.path,
                        detail={"reason": "missing_auth_headers", "method": request.method},
                        status="denied",
                        user_agent=request.headers.get("user-agent"),
                    )
                )
                return JSONResponse({"detail": "Authentication required"}, status_code=401)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' https: data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'"
        )
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("POST", "PUT", "DELETE", "PATCH"):
            origin = request.headers.get("origin") or ""
            host = request.headers.get("host") or ""
            if not origin:
                return JSONResponse({"detail": "CSRF check failed"}, status_code=403)
            origin_host = urlparse(origin).netloc
            if not origin_host or origin_host != host:
                return JSONResponse({"detail": "CSRF check failed"}, status_code=403)
        return await call_next(request)


app = FastAPI(title=APP_TITLE, lifespan=lifespan)
app.add_middleware(CSRFMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(LanguageMiddleware)
app.add_middleware(ProxyAuthMiddleware)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Default JSON error response, plus an audit entry for every 403.

    403s mean an authenticated user was refused: a path-escape attempt
    (`safe_join`) or a non-super-admin reaching the admin area. We log them as
    security events and otherwise reproduce FastAPI's standard error body.
    """
    if exc.status_code == 403:
        await run_in_threadpool(
            functools.partial(
                audit.log_event,
                event_type="access_denied",
                actor=get_email(request) or "-",
                path=request.url.path,
                detail={"reason": "forbidden", "method": request.method},
                status="denied",
                user_agent=request.headers.get("user-agent"),
            )
        )
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


templates = Jinja2Templates(directory="templates")
templates.env.globals["t"] = t
templates.env.globals["get_language"] = get_language
templates.env.globals["get_translations_json"] = lambda: json.dumps(
    get_translations(), ensure_ascii=False
)
templates.env.globals["supported_languages"] = SUPPORTED_LANGUAGES
templates.env.filters["format_size"] = lambda v: format_size(v) if v is not None else ""
templates.env.filters["urlencode_path"] = lambda v: quote(v, safe="/")
def _js_string(v: object) -> str:
    return (
        str(v)
        .replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace('"', '\\"')
        .replace("\n", "\\n")
    )


templates.env.filters["js_string"] = _js_string


def _require_admin(request: Request) -> None:
    if not is_admin(request):
        raise HTTPException(status_code=403, detail="Admin access required")


def require_superadmin(request: Request) -> None:
    """Gate every /admin* route. A refusal raises 403, which the exception
    handler records as an access_denied event."""
    if not is_superadmin(request):
        raise HTTPException(status_code=403, detail="Admin access required")


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/manifest.webmanifest")
def manifest() -> JSONResponse:
    # Per-deployment branding flows from APP_TITLE; manifest content-type matters
    # for some browsers to treat the response as an installable PWA descriptor.
    return JSONResponse(
        {
            "name": APP_TITLE,
            "short_name": APP_TITLE,
            "start_url": "/browse/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#141450",
            "theme_color": "#141450",
            "icons": [
                {"src": f"/static/icon-192.png?v={CACHE_BUSTER}", "sizes": "192x192", "type": "image/png"},
                {"src": f"/static/icon-512.png?v={CACHE_BUSTER}", "sizes": "512x512", "type": "image/png"},
                {"src": f"/static/icon.svg?v={CACHE_BUSTER}", "sizes": "any", "type": "image/svg+xml"},
            ],
        },
        media_type="application/manifest+json",
    )


@app.get("/")
def index():
    return RedirectResponse(url="/browse/", status_code=302)


@app.get("/logout")
async def logout(request: Request):
    """Record a logout event, then hand off to the proxy's sign-out.

    Only logs when auth headers are present, so a speculative prefetch (which
    the proxy would 401 anyway) cannot forge a logout event.
    """
    if get_email(request):
        await arecord(request, "logout")
    return RedirectResponse(url=LOGOUT_URL, status_code=302)


SORTABLE_COLUMNS = ("name", "size", "modified")
PAGE_SIZE = 25
# A folder that spills only a row or two past PAGE_SIZE reads better whole than
# split, so pagination starts once there is a worthwhile second page.
PAGINATION_THRESHOLD = 27


def _sort_key(column: str):
    if column == "size":
        return lambda e: (e["size"] or 0, e["name"].lower())
    if column == "modified":
        return lambda e: (e["modified"], e["name"].lower())
    return lambda e: e["name"].lower()


def _page_window(current: int, total: int, around: int = 2) -> list[int | None]:
    """Compact page list with `None` as ellipsis marker.

    Always includes first and last page; shows `around` neighbours of the current.
    """
    if total <= 7:
        return list(range(1, total + 1))
    pages: list[int | None] = [1]
    start = max(2, current - around)
    end = min(total - 1, current + around)
    if start > 2:
        pages.append(None)
    pages.extend(range(start, end + 1))
    if end < total - 1:
        pages.append(None)
    pages.append(total)
    return pages


@app.get("/browse")
@app.get("/browse/{path:path}")
def browse(request: Request, path: str = "", sort: str = "name", dir: str = "asc", page: int = 1):
    abs_path = safe_join(FILES_ROOT, path)

    if os.path.isfile(abs_path):
        # Only inline-render formats whitelisted in get_mime_type. Anything else
        # (notably SVG) is forced to download to avoid stored-XSS via uploaded files.
        name = os.path.basename(abs_path)
        mime = get_mime_type(name)
        if mime:
            # Inline images are loaded en masse by the gallery, so logging each
            # one would flood the audit log — only deliberate non-image previews
            # (PDF, text) count as a file_view.
            if not is_image(name):
                record(request, "file_view", path=path)
            return FileResponse(abs_path, media_type=mime)
        record(request, "download", path=path)
        return FileResponse(
            abs_path,
            filename=name,
            media_type="application/octet-stream",
        )

    if not os.path.isdir(abs_path):
        raise HTTPException(status_code=404, detail="Not found")

    entries = []
    try:
        with os.scandir(abs_path) as it:
            for entry in it:
                if entry.name.startswith("."):
                    continue
                stat = entry.stat()
                entries.append({
                    "name": entry.name,
                    "is_dir": entry.is_dir(),
                    "size": stat.st_size if entry.is_file() else None,
                    "modified": datetime.fromtimestamp(stat.st_mtime, tz=UTC).astimezone(APP_TZ),
                    "icon_class": get_icon_class(entry.name, entry.is_dir()),
                    "can_inline": can_inline(entry.name) if entry.is_file() else False,
                })
    except PermissionError as e:
        raise HTTPException(status_code=403, detail="Access denied") from e

    # Validate sort params; fall back to defaults silently on bogus input.
    if sort not in SORTABLE_COLUMNS:
        sort = "name"
    if dir not in ("asc", "desc"):
        dir = "asc"

    # Sort folders and files separately so folders always lead, regardless of direction.
    key_fn = _sort_key(sort)
    folders = sorted((e for e in entries if e["is_dir"]), key=key_fn, reverse=(dir == "desc"))
    files = sorted((e for e in entries if not e["is_dir"]), key=key_fn, reverse=(dir == "desc"))
    entries = folders + files

    # The gallery covers the whole folder, not just the current page — a photo
    # show that stops after 25 images would be pointless. Same order as the table.
    # Entries are kept JSON-safe so the template can hand them straight to the viewer.
    gallery = []
    for entry in (e for e in files if is_image(e["name"])):
        rel = f"{path.strip('/')}/{entry['name']}" if path.strip("/") else entry["name"]
        url_path = quote(rel, safe="/")
        gallery.append({
            "name": entry["name"],
            "url": f"/browse/{url_path}?v={int(entry['modified'].timestamp())}",
            "download_url": f"/download/{url_path}",
            "size": format_size(entry["size"] or 0),
            "modified": entry["modified"].strftime("%d.%m.%Y %H:%M"),
        })
    # A folder holding nothing but images opens in the gallery by default; mixed
    # folders keep the table unless the visitor switches over.
    image_folder = bool(gallery) and len(gallery) == len(files) and not folders

    # Paginate. Pagination only renders when total > page_size; the slice below is a no-op otherwise.
    total = len(entries)
    page_size = PAGE_SIZE if total > PAGINATION_THRESHOLD else max(total, 1)
    total_pages = max(1, (total + page_size - 1) // page_size)
    page = max(1, min(page, total_pages))
    start = (page - 1) * page_size
    entries = entries[start : start + page_size]

    breadcrumbs = []
    if path:
        parts = path.strip("/").split("/")
        for i, part in enumerate(parts):
            breadcrumbs.append({
                "name": part,
                "path": "/".join(parts[: i + 1]),
            })

    ctx = common_context(request)
    ctx.update({
        "entries": entries,
        "gallery": gallery,
        "image_folder": image_folder,
        "has_content": total > 0,
        "breadcrumbs": breadcrumbs,
        "current_path": path.strip("/"),
        "sort": sort,
        "dir": dir,
        "page": page,
        "total": total,
        "total_pages": total_pages,
        "page_size": page_size,
        "page_window": _page_window(page, total_pages),
    })
    return templates.TemplateResponse(request, "browse.html", ctx)


@app.get("/download/{path:path}")
def download(request: Request, path: str):
    abs_path = safe_join(FILES_ROOT, path)
    if not os.path.isfile(abs_path):
        raise HTTPException(status_code=404, detail="Not found")
    record(request, "download", path=path)
    return FileResponse(
        abs_path,
        filename=os.path.basename(abs_path),
        media_type="application/octet-stream",
    )


def _within_root(path: str) -> bool:
    """Guard against symlinks inside a folder pointing out of the share."""
    real = os.path.realpath(path)
    root = os.path.realpath(FILES_ROOT)
    return real == root or real.startswith(root + os.sep)


def _collect_zip_members(base_dir: str, names: list[str] | None) -> list[tuple[str, str]]:
    """Resolve a selection into `(absolute path, name inside the archive)` pairs.

    `names` of `None` means "everything in this folder"; folders are walked
    recursively so the archive mirrors the directory tree.
    """
    if names is None:
        names = sorted(n for n in os.listdir(base_dir) if not n.startswith("."))

    members: list[tuple[str, str]] = []
    for name in names:
        # Selections arrive from the client — a name is a plain entry of this
        # folder, never a path. safe_join covers symlink escapes on top.
        if not name or name.startswith(".") or "/" in name or "\\" in name:
            raise HTTPException(status_code=400, detail="Invalid selection")
        abs_path = safe_join(base_dir, name)

        if os.path.isdir(abs_path):
            for root, dirs, files in os.walk(abs_path):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for file_name in sorted(files):
                    if file_name.startswith("."):
                        continue
                    full = os.path.join(root, file_name)
                    if not _within_root(full):
                        continue
                    members.append((full, os.path.join(name, os.path.relpath(full, abs_path))))
        elif os.path.isfile(abs_path):
            members.append((abs_path, name))

    return members


def _zip_response(path: str, names: list[str] | None, request: Request) -> StreamingResponse:
    abs_path = safe_join(FILES_ROOT, path)
    if not os.path.isdir(abs_path):
        raise HTTPException(status_code=404, detail="Not found")

    members = _collect_zip_members(abs_path, names)
    if not members:
        raise HTTPException(status_code=404, detail="Nothing to download")

    archive_name = sanitize_filename(f"{os.path.basename(path.strip('/')) or APP_TITLE or 'eyeshare'}.zip")
    log.info(
        "Streaming %s as ZIP (%d files) to %s",
        path or "/",
        len(members),
        get_email(request),
    )
    record(request, "zip_download", path=path, detail={"files": len(members)})
    headers = attachment_disposition(archive_name)
    # Nothing is buffered on our side; ask intermediary proxies not to buffer either.
    headers["X-Accel-Buffering"] = "no"
    return StreamingResponse(stream_zip(members), media_type="application/zip", headers=headers)


@app.get("/zip")
@app.get("/zip/{path:path}")
def zip_folder(request: Request, path: str = "", n: Annotated[list[str] | None, Query()] = None):
    """Stream a folder — or the `n=` subset of it — as a ZIP.

    The archive is compressed while it is sent; nothing is written to disk or
    held in memory first, so a 40 GB folder costs the same as a single file.
    """
    return _zip_response(path, n or None, request)


@app.post("/zip")
@app.post("/zip/{path:path}")
async def zip_selection(request: Request, path: str = ""):
    """POST form variant of `zip_folder`, for selections too large for a URL."""
    form = await request.form()
    names = [str(v) for v in form.getlist("n")]
    if not names:
        raise HTTPException(status_code=400, detail="No files selected")
    return _zip_response(path, names, request)


@app.post("/api/upload")
async def upload(request: Request):
    _require_admin(request)

    form = await request.form()
    target_path = str(form.get("path", ""))
    abs_target = safe_join(FILES_ROOT, target_path)

    if not os.path.isdir(abs_target):
        raise HTTPException(status_code=400, detail="Target directory does not exist")

    uploaded = []
    for _key, item in form.multi_items():
        if not hasattr(item, "filename") or not item.filename:
            continue

        name = sanitize_filename(item.filename)
        dest = os.path.join(abs_target, name)

        fd, temp_path = tempfile.mkstemp(dir=abs_target)
        try:
            size = 0
            with os.fdopen(fd, "wb") as f:
                while True:
                    chunk = await item.read(64 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="Upload too large")
                    f.write(chunk)
            os.replace(temp_path, dest)
        except Exception:
            log.exception("Upload failed for %s in %s (user=%s)", name, target_path or "/", get_email(request))
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

        uploaded.append({"name": name, "size": size})
        log.info("Uploaded %s (%s) to %s by %s", name, format_size(size), target_path or "/", get_email(request))
        await arecord(
            request, "upload", path=f"{target_path.strip('/')}/{name}".lstrip("/"), detail={"size": size}
        )

    return JSONResponse({"ok": True, "files": uploaded})


@app.post("/api/mkdir")
async def mkdir(request: Request):
    _require_admin(request)

    body = await request.json()
    parent = body.get("path", "")
    name = sanitize_filename(body.get("name", ""))

    abs_parent = safe_join(FILES_ROOT, parent)
    if not os.path.isdir(abs_parent):
        raise HTTPException(status_code=400, detail="Parent directory does not exist")

    new_dir = os.path.join(abs_parent, name)
    if os.path.exists(new_dir):
        raise HTTPException(status_code=409, detail="Already exists")

    os.makedirs(new_dir)
    log.info("Created folder %s/%s by %s", parent or "/", name, get_email(request))
    await arecord(request, "mkdir", path=f"{parent.strip('/')}/{name}".lstrip("/"), detail={"name": name})
    return JSONResponse({"ok": True, "name": name})


@app.post("/api/rename")
async def rename(request: Request):
    _require_admin(request)

    body = await request.json()
    path = body.get("path", "")
    new_name = sanitize_filename(body.get("new_name", ""))

    abs_path = safe_join(FILES_ROOT, path)
    if not os.path.exists(abs_path):
        raise HTTPException(status_code=404, detail="Not found")

    parent = os.path.dirname(abs_path)
    new_path = os.path.join(parent, new_name)
    if os.path.exists(new_path):
        raise HTTPException(status_code=409, detail="Name already taken")

    os.rename(abs_path, new_path)
    log.info("Renamed %s -> %s by %s", path, new_name, get_email(request))
    await arecord(request, "rename", path=path, detail={"new_name": new_name})
    return JSONResponse({"ok": True, "new_name": new_name})


@app.delete("/api/delete")
async def delete(request: Request):
    _require_admin(request)

    body = await request.json()
    path = body.get("path", "")
    if not path:
        raise HTTPException(status_code=400, detail="Path required")

    abs_path = safe_join(FILES_ROOT, path)
    if not os.path.exists(abs_path):
        raise HTTPException(status_code=404, detail="Not found")

    was_dir = os.path.isdir(abs_path)
    if was_dir:
        shutil.rmtree(abs_path)
    else:
        os.remove(abs_path)

    log.info("Deleted %s by %s", path, get_email(request))
    await arecord(request, "delete", path=path, detail={"is_dir": was_dir})
    return JSONResponse({"ok": True})


# ── Admin area ────────────────────────────────────────────────────────────────

# Export caps the number of rows so a huge log can't build an unbounded response.
EXPORT_MAX_ROWS = 10000
EXPORT_COLUMNS = ("id", "ts", "actor", "event_type", "path", "detail", "status", "user_agent", "session_id")


def _csv_safe(value: object) -> object:
    """Neutralise CSV formula injection (OWASP).

    Audit cells carry attacker-influenced text (a folder named `=cmd|...`, a raw
    User-Agent). A cell starting with = + - @ or a control char would run as a
    formula when an admin opens the export in Excel/LibreOffice, so prefix it
    with a single quote to force it to be read as text.
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _event_filters(
    event_type: str | None = None,
    actor: str | None = None,
    path: str | None = None,
    status: str | None = None,
    ts_from: str | None = None,
    ts_to: str | None = None,
) -> dict:
    return {
        "event_type": event_type or None,
        "actor": actor or None,
        "path": path or None,
        "status": status or None,
        "ts_from": ts_from or None,
        "ts_to": ts_to or None,
    }


@app.get("/admin", dependencies=[Depends(require_superadmin)])
def admin_page(request: Request):
    ctx = common_context(request)
    ctx["retention_days"] = audit.config.AUDIT_RETENTION_DAYS
    return templates.TemplateResponse(request, "admin.html", ctx)


@app.get("/admin/api/events", dependencies=[Depends(require_superadmin)])
def admin_events(
    request: Request,
    event_type: str | None = None,
    actor: str | None = None,
    path: str | None = None,
    status: str | None = None,
    ts_from: str | None = None,
    ts_to: str | None = None,
    after_id: int | None = None,
    page: int = 1,
    page_size: int = 50,
) -> JSONResponse:
    result = audit.query_events(
        **_event_filters(event_type, actor, path, status, ts_from, ts_to),
        after_id=after_id,
        page=page,
        page_size=page_size,
    )
    return JSONResponse(result)


@app.get("/admin/api/overview", dependencies=[Depends(require_superadmin)])
def admin_overview() -> JSONResponse:
    return JSONResponse(audit.overview())


@app.get("/admin/api/export", dependencies=[Depends(require_superadmin)])
def admin_export(
    format: str = "csv",
    event_type: str | None = None,
    actor: str | None = None,
    path: str | None = None,
    status: str | None = None,
    ts_from: str | None = None,
    ts_to: str | None = None,
):
    """Export the current filtered view (newest first, capped) as CSV or JSON."""
    rows = audit.query_events(
        **_event_filters(event_type, actor, path, status, ts_from, ts_to),
        page=1,
        page_size=EXPORT_MAX_ROWS,
    )["events"]

    if format == "json":
        return JSONResponse(rows)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(EXPORT_COLUMNS)
    for e in rows:
        detail = e.get("detail")
        writer.writerow([_csv_safe(v) for v in (
            e.get("id"), e.get("ts"), e.get("actor"), e.get("event_type"), e.get("path"),
            json.dumps(detail, ensure_ascii=False) if detail is not None else "",
            e.get("status"), e.get("user_agent"), e.get("session_id"),
        )])
    headers = attachment_disposition("eyeshare-audit.csv")
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8", headers=headers)
