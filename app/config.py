from __future__ import annotations

import os
import time

APP_TITLE = os.getenv("EYESHARE_TITLE", "eyeshare")
APP_VERSION = "v1.2"
FILES_ROOT = os.getenv("EYESHARE_FILES_ROOT", "/data/files")
MAX_UPLOAD_BYTES = int(os.getenv("EYESHARE_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024)))
ADMIN_GROUP_IDS = {
    g.strip() for g in os.getenv("EYESHARE_ADMIN_GROUP_IDS", "").split(",") if g.strip()
}
# ── Super-admin / Audit ───────────────────────────────────────────────────────
# Super-admins may open /admin and read the audit log. This is a SEPARATE gate
# from ADMIN_GROUP_IDS (which grants file-editing): list the OIDC group IDs that
# grant audit access, comma-separated. Super-admins must ALSO be allowed through
# the proxy. Leave empty to disable the admin area entirely (logging still runs).
SUPERADMIN_GROUP_IDS = {
    g.strip() for g in os.getenv("EYESHARE_SUPERADMIN_GROUP_IDS", "").split(",") if g.strip()
}
LOGOUT_URL = os.getenv("EYESHARE_LOGOUT_URL", "/oauth2/sign_out")
# The audit log is a SQLite database on its own volume, outside FILES_ROOT so it
# is never reachable through the browse routes and survives container restarts.
AUDIT_DB_PATH = os.getenv("EYESHARE_AUDIT_DB_PATH", "/data/audit/audit.db")
# Entries older than this are pruned automatically. 0 / empty = keep forever.
AUDIT_RETENTION_DAYS = int(os.getenv("EYESHARE_AUDIT_RETENTION_DAYS", "365") or 0)
# A fresh "session_start" event is logged for a user after this idle gap.
SESSION_IDLE_MINUTES = int(os.getenv("EYESHARE_SESSION_IDLE_MINUTES", "30") or 30)
BRAND_LOGO_URL = os.getenv("EYESHARE_BRAND_LOGO_URL") or ""
FOOTER_LINKS = os.getenv("EYESHARE_FOOTER_LINKS", "")
COPYRIGHT_TEXT = os.getenv("EYESHARE_COPYRIGHT_TEXT", "")
CACHE_BUSTER = str(int(time.time()))
