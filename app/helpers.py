from __future__ import annotations

import os
import re
from urllib.parse import quote

from fastapi import HTTPException, Request

from app.config import (
    ADMIN_GROUP_IDS,
    APP_TITLE,
    APP_VERSION,
    BRAND_LOGO_URL,
    CACHE_BUSTER,
    COPYRIGHT_TEXT,
    FOOTER_LINKS,
    LOGOUT_URL,
    SUPERADMIN_GROUP_IDS,
)
from app.i18n import t


def get_email(request: Request) -> str:
    return (
        request.headers.get("x-forwarded-email")
        or request.headers.get("x-auth-request-email")
        or request.headers.get("x-forwarded-user")
        or ""
    )


def _user_groups(request: Request) -> set[str]:
    groups_raw = request.headers.get("x-forwarded-groups", "")
    return {g.strip() for g in re.split(r"[,| ]+", groups_raw) if g.strip()}


def is_admin(request: Request) -> bool:
    if not ADMIN_GROUP_IDS:
        return False
    return bool(ADMIN_GROUP_IDS & _user_groups(request))


def is_superadmin(request: Request) -> bool:
    """True when one of the user's groups grants audit access.

    A separate gate from `is_admin`: super-admins may open /admin and read the
    audit log. Empty SUPERADMIN_GROUP_IDS means the admin area is disabled.
    """
    if not SUPERADMIN_GROUP_IDS:
        return False
    return bool(SUPERADMIN_GROUP_IDS & _user_groups(request))


def safe_join(base: str, *paths: str) -> str:
    joined = os.path.join(base, *paths)
    real_base = os.path.realpath(base)
    real_joined = os.path.realpath(joined)
    if real_joined != real_base and not real_joined.startswith(real_base + os.sep):
        raise HTTPException(status_code=403, detail="Access denied")
    return real_joined


def sanitize_filename(name: str) -> str:
    name = name.replace("\0", "")
    # Remove characters forbidden on Windows and macOS: \ / : * ? " < > |
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    name = name.replace("..", "_")
    name = name.lstrip(".")
    name = re.sub(r"\s+", " ", name).strip()
    name = name[:255]
    if not name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return name


def format_size(size_bytes: int) -> str:
    if size_bytes >= 1_073_741_824:
        return f"{size_bytes / 1_073_741_824:,.1f} GB".replace(",", ".")
    if size_bytes >= 1_048_576:
        return f"{size_bytes / 1_048_576:,.1f} MB".replace(",", ".")
    if size_bytes >= 1024:
        return f"{size_bytes / 1024:,.0f} KB".replace(",", ".")
    return f"{size_bytes} B"


def get_icon_class(name: str, is_dir: bool = False) -> str:
    if is_dir:
        return "icon-folder"
    ext = os.path.splitext(name)[1].lower()
    if ext == ".pdf":
        return "icon-pdf"
    if ext in (".doc", ".docx"):
        return "icon-word"
    if ext in (".xls", ".xlsx"):
        return "icon-excel"
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"):
        return "icon-image"
    return "icon-file"


IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def is_image(name: str) -> bool:
    """Whether the file can be shown in the gallery.

    Deliberately narrower than `get_icon_class`: SVG is never rendered inline
    (see `get_mime_type`), so it must not end up in the photo view either.
    """
    return os.path.splitext(name)[1].lower() in IMAGE_EXTENSIONS


def attachment_disposition(filename: str) -> dict[str, str]:
    """Content-Disposition header that survives non-ASCII names.

    Sends both the ASCII-sanitised `filename` for old clients and the RFC 5987
    `filename*` form that modern browsers prefer.
    """
    fallback = re.sub(r"[^A-Za-z0-9._ -]", "_", filename).strip() or "download.zip"
    quoted = quote(filename, safe="")
    return {"Content-Disposition": f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quoted}'}


def get_mime_type(name: str) -> str | None:
    # Only inline-render formats that cannot execute scripts in the browser.
    # SVG is intentionally excluded — it can carry <script> and would be a stored XSS vector.
    ext = os.path.splitext(name)[1].lower()
    mime_map = {
        ".pdf": "application/pdf",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".txt": "text/plain",
    }
    return mime_map.get(ext)


def can_inline(name: str) -> bool:
    return get_mime_type(name) is not None


def _parse_footer_links(s: str) -> list[dict[str, str]]:
    if not s:
        return []
    links = []
    for part in s.split(","):
        if "|" in part:
            label, url = part.split("|", 1)
            links.append({"label": label.strip(), "url": url.strip()})
    return links


_footer_links = _parse_footer_links(FOOTER_LINKS)


def common_context(request: Request) -> dict:
    user_name = get_email(request) or t("common.logged_in")
    return {
        "request": request,
        "logout_url": LOGOUT_URL,
        "brand_logo_url": BRAND_LOGO_URL,
        "current_user": user_name,
        "is_admin": is_admin(request),
        "is_superadmin": is_superadmin(request),
        "app_title": APP_TITLE,
        "app_version": APP_VERSION,
        "footer_links": _footer_links,
        "copyright_text": COPYRIGHT_TEXT,
        "v": CACHE_BUSTER,
    }
