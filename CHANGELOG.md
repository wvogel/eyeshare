# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.2.1] — 2026-12-14

### Fixed

- `deploy.sh` exited with an error after a successful rollout when there was no
  older release image to remove, so the deployment was reported as failed.

## [1.2.0] — 2026-12-14

### Added

- Super-admin area with an audit log at `/admin`: an overview (events today,
  active users, total, retention, top actions) plus a filterable, self-refreshing
  event list with CSV/JSON export. Every file action — downloads, inline previews
  of non-image files, uploads, folder create/rename/delete, ZIP downloads — is
  recorded, along with session starts, logouts and denied access (missing auth
  headers, path-escape attempts, non-super-admins hitting `/admin`). Events live
  in SQLite on its own bind mount (`EYESHARE_AUDIT_DB_PATH`, default
  `/data/audit/audit.db`), outside `/data/files` so they are never served, and are
  pruned after `EYESHARE_AUDIT_RETENTION_DAYS` (default 365; `0` = keep forever).
  The area is a **separate** gate from the file-editing admin: it is granted by its
  own `EYESHARE_SUPERADMIN_GROUP_IDS` (empty disables the area; logging still runs).
  CSV export neutralises formula injection and the acting user's email is captured
  per event. Session starts are inferred from activity after an idle gap
  (`EYESHARE_SESSION_IDLE_MINUTES`, default 30).
- Sortable column headers in the file list. Clicking *Name*, *Size*, or
  *Modified* sorts the current folder by that column and toggles the
  direction on subsequent clicks. Folders are always grouped at the top
  regardless of sort direction. Sort state is preserved across folder
  navigation via query parameters (`?sort=…&dir=…`), so a sort applied at
  one level carries into subfolders.
- Pagination at 25 entries per page. Folders with more than 25 items show a
  page navigator with `Previous` / `Next`, numbered pages, and ellipses for
  large page counts. Sort and pagination are independent: switching sort
  resets to page 1, switching page preserves sort.
- Gallery view for folders containing images (JPG, PNG, GIF, WebP), with a
  list/gallery switch that is remembered per browser. Folders holding nothing
  but images open in the gallery; every other folder keeps the list unless the
  visitor switches over. The gallery always spans the whole folder, not just
  the current page.
- Full-screen photo viewer: arrow keys, on-screen arrows and swipe to move
  between images, `Space` for the slideshow, `f` for fullscreen, `Esc` to
  close, plus per-image download. Neighbouring images are preloaded so
  stepping through a folder is instant.
- ZIP download, streamed. `GET /zip/<folder>` packs a whole folder
  (subfolders included), `?n=…` limits it to a selection; both views offer
  checkboxes and an *All as ZIP* button. The archive is compressed while it is
  being sent — nothing is written to a temp file or held in memory first, so a
  40 GB folder costs no more server memory than a single file. Already-
  compressed members (JPEG, MP4, …) are stored rather than deflated.

### Changed

- Releases roll out from the registry instead of being built on every server.
  The pipeline of a tag `vX.Y.Z` builds the image once and pushes it to the
  registry; `deploy.sh` pulls it when `EYESHARE_IMAGE` is set in `.env` and
  only then restarts, so a failed pull leaves the running version up. Without
  `EYESHARE_IMAGE` the server builds locally as before. Only a release tag
  rolls out now — a push to `main` just runs the checks.
- The brand logo in the header is now two thirds of its previous size
  (30 px → 20 px), and the header bar itself is slimmer (48 px → 38 px).
- The light theme is rebuilt on the Smile Eyes palette — `#141450` navy,
  `#4A7EB5` blue, `#FFFF00` yellow, `#EFE7DB` sand, `#F8F5F2` paper,
  `#D8DDCE` sage — with white card surfaces. Two values stay outside it on
  purpose: the destructive red, so deleting does not look like every other
  action, and the folder icon's Explorer amber, where the colour is the
  affordance. Muted text is navy mixed towards paper, which keeps it in the
  palette and above 5:1 contrast. The dark theme is unchanged.
- Buttons, the view switch, and the pagination navigator now share one visual
  language: white with a sage border for normal, a wash of brand blue with
  navy text for primary and for "you are here". Solid navy fills are gone
  from page content; the header keeps them.
- Table heads sit on sage rather than sand, which is identical to the page
  background in the new light theme and made the header row disappear.
- Pagination starts at 28 entries instead of 26. A folder that spills a row
  or two past the 25-per-page limit now stays on one page.
- Dependencies updated to the latest releases: FastAPI 0.116 → 0.165,
  Uvicorn 0.35 → 0.56, python-multipart 0.0.20 → 0.0.34, and (dev) pytest
  8.3 → 9.2, httpx 0.28 → 0.29, Ruff 0.8 → 0.17. FastAPI 0.165 pulls in
  Starlette 1.x, whose `TemplateResponse` now takes the request first
  (`TemplateResponse(request, name, context)`); the two call sites were
  migrated accordingly.
- Runtime and CI moved to Python 3.15 (Docker base image and the `lint`/`test`
  CI images, `3.12-slim` → `3.15-slim`; Ruff `target-version` → `py315`).
- Removed the per-project SAST override; Semgrep and Bandit are mandatory in the shared `it/ci-templates` template now.
- README: Python 3.15 badge.

### Fixed

- The current page in the pagination navigator was unreadable in dark mode
  (light text on a light background); it referenced a `--text` variable that
  does not exist. Same for the active sort-column header.
- `<a class="btn">` rendered taller than `<button class="btn">` because the
  anchor inherited the body line height — visible on *Everything as ZIP* next
  to its neighbours. `.btn` now pins its own line height.

### Security

- CI now runs the shared `it/ci-templates` SAST template (Semgrep + Bandit)
  in an obligatory `security` stage: `allow_failure` is flipped to `false`, so
  ERROR / MEDIUM+ findings fail the pipeline and block deploy. The repository
  was triaged clean first — the two `audit.py` dynamic-SQL queries (safe:
  fixed column fragments only, every value bound as a parameter) carry a
  `# nosec B608` note, and Semgrep's SQLAlchemy-only `sqlalchemy-execute-raw-query`
  rule is switched off project-wide (eyeshare uses sqlite3 directly, so it only
  produced false positives).

## [1.1.0] — 2026-04-18

First public release.

### Features

- Multi-user file browser with role-based access control: authenticated users
  browse and download, members of configured OIDC groups manage content.
- Drag-and-drop upload with size preview and progress bar.
- Inline preview for PDFs and non-executable images (PNG, JPG, GIF, WebP).
- Per-instance branding: configurable title, logo, footer links, and
  copyright text via `EYESHARE_*` environment variables.
- Light, dark, and auto theme with persistent preference.
- German and English UI, switchable per user.
- Bundled Valkey session store as part of the compose stack.
- Multi-instance friendly: one codebase, many deployments on the same host.

### Security

- `oauth2-proxy` with OIDC for authentication; group-based authorisation via
  `X-Forwarded-Groups`.
- `ProxyAuthMiddleware`: refuses requests without `X-Forwarded-Email` /
  `X-Forwarded-User` headers with `401`, as defense-in-depth against direct
  access bypassing the proxy.
- Path traversal protection via `realpath` validation in `safe_join`.
- Filename sanitization compatible with Windows, macOS, and Linux.
- CSRF protection with Origin-header verification (`urllib.parse.urlparse`).
- SVG uploads are forced to `Content-Disposition: attachment` to prevent
  stored XSS via inline rendering.
- Content-Security-Policy, `X-Frame-Options`, `X-Content-Type-Options`,
  `Referrer-Policy`, `Permissions-Policy`, `Cache-Control`.
- Atomic uploads via temp-file + `os.replace`.
- Non-root container (UID 1000) listening on port `8080`.
- Admin operations (upload, mkdir, rename, delete) log the acting user's
  email for audit purposes.

### Infrastructure

- Docker Compose stack with bundled `valkey/valkey:8.0-alpine` session store
  and pinned `quay.io/oauth2-proxy/oauth2-proxy:v7.15.2`.
- `deploy.sh` is idempotent: ensures the data volume is owned by UID 1000
  and runs `docker compose down/up` with `--remove-orphans`.
- pytest suite covering `safe_join`, `sanitize_filename`, auth header
  parsing, CSRF, the proxy-bypass middleware, and a regression test for
  the SVG inline-render XSS.
- GitLab CI runs `ruff` and `pytest` before the deploy webhook fires.
- `renovate.json` for automated dependency updates with Docker digest pinning.

### Documentation

- English and German docs under `docs/en/` and `docs/de/` covering
  architecture, configuration, and deployment.
- Dark-mode architecture diagram as SVG and PNG, in both languages.
- `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`,
  `.editorconfig`, `Makefile`.
- README in English and German (`README.md`, `README.de.md`).

### Notes

This is the first version released under the `eyeshare` name. Earlier
internal versions (`1.0.x`) are not documented here; the public history
starts with `1.1.0`.
