# Konfiguration

Alle Konfiguration läuft über Umgebungsvariablen. Anwendungs-Variablen
haben das Prefix `EYESHARE_*`, der `oauth2-proxy` nutzt `OAUTH2_PROXY_*`.
`TZ` ist eine Standard-Docker-Variable und bleibt ohne Prefix.

`.env.example` nach `.env` kopieren und anpassen.

## Anwendung (`.env`)

| Variable | Default | Beschreibung |
|---|---|---|
| `EYESHARE_TITLE` | `eyeshare` | Titel in Header, Footer und Browser-Tab |
| `EYESHARE_OAUTH2_CONTAINER_NAME` | `oauth2-eyeshare` | Container-Name für oauth2-proxy (eindeutig pro Instanz) |
| `EYESHARE_FILES_ROOT` | `/data/files` | Speicher-Pfad im Container |
| `EYESHARE_MAX_UPLOAD_BYTES` | `524288000` | Maximale Upload-Größe in Bytes (Default 500 MB) |
| `EYESHARE_ADMIN_GROUP_IDS` | *(leer)* | Kommagetrennte OIDC-Gruppen-IDs, die Admin-Rechte erhalten |
| `EYESHARE_LOGOUT_URL` | `/oauth2/sign_out` | URL des Logout-Endpunkts |
| `EYESHARE_BRAND_LOGO_URL` | *(leer)* | Optionale Logo-URL für den Header |
| `EYESHARE_FOOTER_LINKS` | *(leer)* | Footer-Links im Format `Label1\|URL1,Label2\|URL2` |
| `EYESHARE_COPYRIGHT_TEXT` | *(leer)* | Copyright-Text im Footer |
| `TZ` | `Europe/Berlin` | Zeitzone (Standard-Docker-Variable) |

## OAuth2-Proxy (`oauth2-proxy.env`)

Vollständige Liste in [`oauth2-proxy.env.example`](../../oauth2-proxy.env.example).
Am häufigsten angepasst:

| Variable | Beschreibung |
|---|---|
| `OAUTH2_PROXY_CLIENT_ID` / `CLIENT_SECRET` | OIDC-Credentials vom Provider |
| `OAUTH2_PROXY_OIDC_ISSUER_URL` | Issuer-URL des Providers |
| `OAUTH2_PROXY_COOKIE_SECRET` | 32-Zeichen zufällige Zeichenkette |
| `OAUTH2_PROXY_COOKIE_DOMAINS` / `WHITELIST_DOMAINS` | Eigene öffentliche Domain |
| `OAUTH2_PROXY_REDIRECT_URL` | `https://<deine-domain>/oauth2/callback` |
| `OAUTH2_PROXY_ALLOWED_GROUPS` | Alle OIDC-Gruppen-IDs, die der Proxy durchlässt |
| `OAUTH2_PROXY_UPSTREAMS` | `http://app:8080/` |

## Mehrere Instanzen auf einem Host

Jedes Deployment braucht ein eigenes Arbeitsverzeichnis, eine eigene `.env`,
eine eigene `oauth2-proxy.env` sowie einen eigenen
`EYESHARE_OAUTH2_CONTAINER_NAME`, damit Container-Namen eindeutig bleiben.
Siehe [Deployment](deployment.md).
