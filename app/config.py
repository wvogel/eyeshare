from __future__ import annotations

import os
import time

APP_TITLE = os.getenv("EYESHARE_TITLE", "eyeshare")
APP_VERSION = "v1.1"
FILES_ROOT = os.getenv("EYESHARE_FILES_ROOT", "/data/files")
MAX_UPLOAD_BYTES = int(os.getenv("EYESHARE_MAX_UPLOAD_BYTES", str(500 * 1024 * 1024)))
ADMIN_GROUP_IDS = {
    g.strip() for g in os.getenv("EYESHARE_ADMIN_GROUP_IDS", "").split(",") if g.strip()
}
LOGOUT_URL = os.getenv("EYESHARE_LOGOUT_URL", "/oauth2/sign_out")
BRAND_LOGO_URL = os.getenv("EYESHARE_BRAND_LOGO_URL") or ""
FOOTER_LINKS = os.getenv("EYESHARE_FOOTER_LINKS", "")
COPYRIGHT_TEXT = os.getenv("EYESHARE_COPYRIGHT_TEXT", "")
CACHE_BUSTER = str(int(time.time()))
