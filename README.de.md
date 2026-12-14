# eyeshare

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.116-009688.svg)](https://fastapi.tiangolo.com)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![GitHub stars](https://img.shields.io/github/stars/wvogel/eyeshare?style=social)](https://github.com/wvogel/eyeshare)

*Read this in [English](README.md).*

Generisches, selbst gehostetes Datei-Sharing hinter `oauth2-proxy`.
Authentifizierte Nutzer durchsuchen und laden herunter; Mitglieder
konfigurierter OIDC-Gruppen verwalten Inhalte per Drag-and-Drop-Upload,
Umbenennen und Löschen. Titel, Logo, Footer und Admin-Gruppen sind pro
Deployment konfigurierbar — eine Codebasis, beliebig viele Instanzen.

> **Sicherheitshinweis.** Die App vertraut den `X-Forwarded-*` Headern, die
> `oauth2-proxy` setzt. Sie **muss** ausschließlich hinter diesem Proxy
> laufen; der App-Container-Port darf nie direkt nach außen exponiert werden.
> `ProxyAuthMiddleware` lehnt Requests ohne Auth-Header als Defense-in-Depth
> ab, aber das ist Backstop, nicht Hauptschutz. Siehe [SECURITY.md](SECURITY.md).

![Architektur](docs/diagrams/architecture.de.svg)

## Features

- Ordner- und Datei-Browser mit Breadcrumb-Navigation
- Galerie-Ansicht mit Vollbild-Betrachter, Diashow, Tastatur- und Wisch-Navigation —
  jederzeit auf die Listenansicht umschaltbar, Standard in reinen Bildordnern
- ZIP-Download ganzer Ordner oder einer Auswahl, gepackt während des Sendens
  (nichts wird vorher serverseitig zwischengespeichert)
- Inline-Vorschau für PDFs und nicht-ausführbare Bilder (PNG, JPG, GIF, WebP)
- Drag-and-Drop-Upload mit Größen-Vorschau und Fortschrittsbalken
- Admin-Badge und Schreib-Aktionen nur für Mitglieder konfigurierter OIDC-Gruppen
- Super-Admin-Bereich mit Audit-Log: ein filterbares, sich selbst aktualisierendes
  Protokoll von Downloads, Vorschauen, Uploads, Ordner-Aktionen, Sitzungsstarts,
  Logouts und abgelehnten Zugriffen, mit CSV/JSON-Export — nur für eine eigene,
  von den Schreib-Admins getrennte Gruppe
- Light-, Dark- und Auto-Theme, vom Nutzer umschaltbar
- Deutsche und englische UI, pro Nutzer umschaltbar
- Branding pro Instanz (Titel, Logo, Footer, Copyright)
- Teilbare Direkt-URLs zu einzelnen Dateien

## Sicherheit

- `oauth2-proxy` mit OIDC (Entra ID, Keycloak, Google, …)
- Gruppenbasierte Autorisierung via `X-Forwarded-Groups`
- `ProxyAuthMiddleware` lehnt Requests ohne Auth-Header ab
- `safe_join` mit `realpath`-Validierung gegen Path-Traversal
- CSRF-Schutz via Origin-Header-Check (`urllib.parse.urlparse`)
- Content-Security-Policy, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`
- Atomare Uploads via tempfile + `os.replace`
- Dateinamen-Sanitisierung (Windows-, macOS-, Linux-kompatibel)
- SVG-Uploads werden als Download ausgeliefert — kein Stored-XSS-Vektor
- Non-root-Container (UID 1000) auf Port `8080`
- Aktionen werden in einem Audit-Log festgehalten (SQLite auf eigenem Pfad, außerhalb
  von `/data/files`); der Super-Admin-Bereich ist über `EYESHARE_SUPERADMIN_GROUP_IDS`
  abgesichert, und abgelehnte Zugriffe werden selbst protokolliert

Für das Threat-Model und Meldung von Schwachstellen siehe [SECURITY.md](SECURITY.md).

### Super-Admin-Bereich & Audit-Log

`EYESHARE_SUPERADMIN_GROUP_IDS` in der `.env` auf eine oder mehrere OIDC-Gruppen-IDs
setzen (kommasepariert). Dies ist ein **eigener** Zugang, getrennt von
`EYESHARE_ADMIN_GROUP_IDS` (das die Schreib-Aktionen freischaltet): Super-Admins
müssen keine Datei-Admins sein und umgekehrt. Mitglieder — die zusätzlich durch den
Proxy gelassen werden müssen — bekommen einen Admin-Link in der Kopfzeile und Zugriff
auf `/admin`: eine Übersicht plus ein filterbares, sich selbst aktualisierendes
Ereignis-Log mit CSV/JSON-Export. Ereignisse liegen in SQLite unter
`EYESHARE_AUDIT_DB_PATH` (Standard `/data/audit/audit.db`, eigener Bind-Mount außerhalb
von `/data/files`) und werden nach `EYESHARE_AUDIT_RETENTION_DAYS` geprunt (Standard
365; `0` = unbegrenzt). Echte Fehl-Logins behandelt der OIDC-Provider/oauth2-proxy und
erreichen die App nie; das Log erfasst stattdessen abgelehnte Zugriffe auf App-Ebene
(fehlende Auth-Header, Path-Escape-Versuche, Nicht-Super-Admins an `/admin`). Ist
`EYESHARE_SUPERADMIN_GROUP_IDS` leer, ist der Admin-Bereich abgeschaltet — das Logging
läuft trotzdem weiter.

## Schnellstart

```sh
cp .env.example .env                          # Werte anpassen
cp oauth2-proxy.env.example oauth2-proxy.env  # OIDC-Credentials eintragen
docker network create shared-npm 2>/dev/null || true
docker compose up -d --build
```

Danach `https://deine-domain.example.com/` im Browser öffnen.

> **Vor `oauth2-proxy` gehört ein TLS-terminierender Reverse-Proxy.**
> Der eyeshare-Stack spricht intern nur HTTP; HTTPS wird außerhalb
> terminiert. [Nginx Proxy Manager](https://nginxproxymanager.com/) ist die
> einfachste Option und hängt sich sauber an das `shared-npm`-Docker-Netzwerk,
> dem `oauth2-proxy` beitritt. Caddy, Traefik, nginx oder jeder andere
> Reverse-Proxy, der TLS terminieren und an ein Docker-Netzwerk weiterleiten
> kann, funktioniert genauso.

Übliche Tasks:

```sh
make test        # pytest
make lint        # ruff
make check       # lint + test
make diagrams    # regeneriert docs/diagrams/*.png aus *.svg
make run         # docker compose up --build
make down        # docker compose down --remove-orphans
```

## Dokumentation

- [docs/de/](docs/de/README.md) — Deutsche Docs
- [docs/en/](docs/en/README.md) — English docs
- Architektur: [DE](docs/de/architecture.md) · [EN](docs/en/architecture.md)
- Konfiguration: [DE](docs/de/configuration.md) · [EN](docs/en/configuration.md)
- Deployment: [DE](docs/de/deployment.md) · [EN](docs/en/deployment.md)

## Tech-Stack

- **Backend:** Python 3.12, FastAPI, Jinja2, Uvicorn
- **Frontend:** Vanilla JS, CSS Custom Properties
- **Auth:** oauth2-proxy, OIDC
- **Deployment:** Docker Compose, GitLab CI/CD

## Projektstruktur

```
eyeshare/
├── app/
│   ├── main.py              FastAPI-App, Routes, Middleware
│   ├── config.py            Env-Var-Laden
│   ├── helpers.py           safe_join, is_admin, format_size, …
│   └── i18n/                Sprach-System via ContextVars
├── templates/               Jinja2-Templates
├── static/                  CSS, JS, Favicon
├── tests/                   pytest — sicherheitskritische Helper
├── docs/
│   ├── de/ · en/            Kurze Docs in beiden Sprachen
│   └── diagrams/            Architektur-SVG + PNG, DE + EN
├── Dockerfile
├── docker-compose.yml
├── Makefile                 make help
├── .gitlab-ci.yml           Lint → Test → Image → Webhook-Deploy
├── renovate.json            Automatische Dependency-Updates
├── .env.example
└── oauth2-proxy.env.example
```

## Mitmachen

Siehe [CONTRIBUTING.md](CONTRIBUTING.md). Mit deiner Teilnahme stimmst du
dem [Code of Conduct](CODE_OF_CONDUCT.md) zu. Sicherheits-Themen bitte über
[SECURITY.md](SECURITY.md) melden, keine öffentlichen Issues.

## Lizenz

[MIT](LICENSE)
