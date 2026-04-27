# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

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
