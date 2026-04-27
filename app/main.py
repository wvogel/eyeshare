from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from urllib.parse import quote, urlparse
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import APP_TITLE, FILES_ROOT, MAX_UPLOAD_BYTES
from app.helpers import (
    can_inline,
    common_context,
    format_size,
    get_email,
    get_icon_class,
    get_mime_type,
    is_admin,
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

APP_TZ = ZoneInfo(os.getenv("TZ", "Europe/Berlin"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("eyeshare")


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(FILES_ROOT, exist_ok=True)
    yield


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

    BYPASS_PATHS = ("/healthz",)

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


@app.get("/healthz")
def healthz() -> JSONResponse:
    return JSONResponse({"status": "ok"})


@app.get("/")
def index():
    return RedirectResponse(url="/browse/", status_code=302)


SORTABLE_COLUMNS = ("name", "size", "modified")
PAGE_SIZE = 25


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
        mime = get_mime_type(os.path.basename(abs_path))
        if mime:
            return FileResponse(abs_path, media_type=mime)
        return FileResponse(
            abs_path,
            filename=os.path.basename(abs_path),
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

    # Paginate. Pagination only renders when total > PAGE_SIZE; the slice below is a no-op otherwise.
    total = len(entries)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(page, total_pages))
    start = (page - 1) * PAGE_SIZE
    entries = entries[start : start + PAGE_SIZE]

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
        "breadcrumbs": breadcrumbs,
        "current_path": path.strip("/"),
        "sort": sort,
        "dir": dir,
        "page": page,
        "total": total,
        "total_pages": total_pages,
        "page_size": PAGE_SIZE,
        "page_window": _page_window(page, total_pages),
    })
    return templates.TemplateResponse("browse.html", ctx)


@app.get("/download/{path:path}")
def download(path: str):
    abs_path = safe_join(FILES_ROOT, path)
    if not os.path.isfile(abs_path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(
        abs_path,
        filename=os.path.basename(abs_path),
        media_type="application/octet-stream",
    )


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

    if os.path.isdir(abs_path):
        shutil.rmtree(abs_path)
    else:
        os.remove(abs_path)

    log.info("Deleted %s by %s", path, get_email(request))
    return JSONResponse({"ok": True})
