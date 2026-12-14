# eyeshare

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.15](https://img.shields.io/badge/python-3.15-blue.svg)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.116-009688.svg)](https://fastapi.tiangolo.com)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![GitHub stars](https://img.shields.io/github/stars/wvogel/eyeshare?style=social)](https://github.com/wvogel/eyeshare)

*Read this in [Deutsch](README.de.md).*

Generic, self-hosted file-sharing behind `oauth2-proxy`. Authenticated users
browse and download; members of configured OIDC groups manage content with
drag-and-drop uploads, rename, and delete. Title, logo, footer, and admin
groups are per-deployment — one codebase, many instances.

> **Security note.** The app trusts the `X-Forwarded-*` headers set by
> `oauth2-proxy`. It **must** run exclusively behind that proxy; never
> expose the app container port directly. `ProxyAuthMiddleware` refuses
> requests without auth headers as defense-in-depth, but that is a backstop,
> not a primary control. See [SECURITY.md](SECURITY.md).

![architecture](docs/diagrams/architecture.en.svg)

## Features

- Folder and file browsing with breadcrumb navigation
- Gallery view with full-screen viewer, slideshow, keyboard and swipe navigation —
  switchable back to the list at any time, and the default in image-only folders
- ZIP download of a whole folder or a hand-picked selection, compressed on the fly
  while it is sent (nothing is staged on the server first)
- Inline preview for PDFs and non-executable images (PNG, JPG, GIF, WebP)
- Drag-and-drop upload with size preview and progress bar
- Admin badge and write actions only for members of configured OIDC groups
- Super-admin area with an audit log: a filterable, self-refreshing record of
  downloads, previews, uploads, folder actions, session starts, logouts and
  denied access, with CSV/JSON export — gated by its own group, separate from
  the write admins
- Light, dark, and auto theme, user-switchable
- German and English UI, switchable per user
- Per-instance branding (title, logo, footer, copyright)
- Shareable direct URLs to individual files

## Security

- `oauth2-proxy` with OIDC (Entra ID, Keycloak, Google, …)
- Group-based authorisation via `X-Forwarded-Groups`
- `ProxyAuthMiddleware` rejects requests without auth headers
- `safe_join` with `realpath` validation against path traversal
- CSRF protection via Origin-header check (`urllib.parse.urlparse`)
- Content-Security-Policy, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`
- Atomic uploads via tempfile + `os.replace`
- Filename sanitisation (Windows, macOS, Linux compatible)
- SVG uploads are served as downloads — no stored-XSS vector
- Non-root container (UID 1000) on port `8080`
- Actions are kept in an audit log (SQLite on its own path, outside `/data/files`);
  the super-admin area is gated by `EYESHARE_SUPERADMIN_GROUP_IDS`, and denied
  access is itself recorded

For threat model and reporting see [SECURITY.md](SECURITY.md).

### Super-admin area & audit log

Set `EYESHARE_SUPERADMIN_GROUP_IDS` in `.env` to one or more OIDC group IDs
(comma-separated). This is a **separate** gate from `EYESHARE_ADMIN_GROUP_IDS`
(which grants the write actions): super-admins need not be file admins and vice
versa. Members — who must also be let through the proxy — get an admin link in the
header and access to `/admin`: an overview plus a filterable, self-refreshing event
log with CSV/JSON export. Events live in SQLite at `EYESHARE_AUDIT_DB_PATH` (default
`/data/audit/audit.db`, its own bind mount outside `/data/files`) and are pruned
after `EYESHARE_AUDIT_RETENTION_DAYS` (default 365; `0` = keep forever). Real failed
logins are handled by the OIDC provider/oauth2-proxy and never reach the app; the log
instead captures app-level denials (missing auth headers, path-escape attempts,
non-super-admins hitting `/admin`). Leaving `EYESHARE_SUPERADMIN_GROUP_IDS` empty
disables the admin area — logging still runs.

## Quick start

```sh
cp .env.example .env                          # edit values
cp oauth2-proxy.env.example oauth2-proxy.env  # fill in OIDC credentials
docker network create shared-npm 2>/dev/null || true
docker compose up -d --build
```

Then visit `https://your-domain.example.com/`.

> **You need a TLS-terminating reverse proxy in front of `oauth2-proxy`.**
> eyeshare's stack speaks plain HTTP internally; HTTPS is expected to be
> terminated externally. [Nginx Proxy Manager](https://nginxproxymanager.com/)
> is the easiest option and pairs well with the `shared-npm` Docker network
> that `oauth2-proxy` joins. Caddy, Traefik, plain nginx, or anything else
> that can terminate TLS and forward to a container on a Docker network
> works equally well.

Common tasks:

```sh
make test        # pytest
make lint        # ruff
make check       # lint + test
make diagrams    # regenerate docs/diagrams/*.png from *.svg
make run         # docker compose up --build
make down        # docker compose down --remove-orphans
```

## Documentation

- [docs/en/](docs/en/README.md) — English docs
- [docs/de/](docs/de/README.md) — German docs
- Architecture: [EN](docs/en/architecture.md) · [DE](docs/de/architecture.md)
- Configuration: [EN](docs/en/configuration.md) · [DE](docs/de/configuration.md)
- Deployment: [EN](docs/en/deployment.md) · [DE](docs/de/deployment.md)

## Tech stack

- **Backend:** Python 3.15, FastAPI, Jinja2, Uvicorn
- **Frontend:** Vanilla JS, CSS Custom Properties
- **Auth:** oauth2-proxy, OIDC
- **Deployment:** Docker Compose, GitLab CI/CD

## Project structure

```
eyeshare/
├── app/
│   ├── main.py              FastAPI app, routes, middleware
│   ├── config.py            env-var loading
│   ├── helpers.py           safe_join, is_admin, format_size, …
│   └── i18n/                context-var-based language switch
├── templates/               Jinja2 templates
├── static/                  CSS, JS, favicon
├── tests/                   pytest — security-critical helpers
├── docs/
│   ├── en/ · de/            short docs, both languages
│   └── diagrams/            architecture SVG + PNG, EN + DE
├── Dockerfile
├── docker-compose.yml
├── Makefile                 make help
├── .gitlab-ci.yml           lint → test → image → webhook deploy
├── renovate.json            automated dependency updates
├── .env.example
└── oauth2-proxy.env.example
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). By participating you agree to the
[Code of Conduct](CODE_OF_CONDUCT.md). Security issues: please follow
[SECURITY.md](SECURITY.md), do not open public issues.

## License

[MIT](LICENSE)
