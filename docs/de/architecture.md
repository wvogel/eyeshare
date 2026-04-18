# Architektur

![Architektur](../diagrams/architecture.de.svg)

eyeshare ist eine kleine FastAPI-Anwendung, die **ausschließlich hinter
einem authentifizierenden Reverse-Proxy** (standardmäßig `oauth2-proxy`)
sicher betrieben werden kann. Die App vertraut HTTP-Headern, die der Proxy
setzt, um den Nutzer zu identifizieren.

## Request-Fluss

1. Der Browser erreicht den öffentlichen Reverse-Proxy über HTTPS.
2. Der Reverse-Proxy reicht den Request an `oauth2-proxy` im
   Container-Netzwerk weiter.
3. `oauth2-proxy` authentifiziert den Benutzer über einen externen
   OIDC-Provider (Entra ID, Keycloak, Google, …) und legt die Session in
   einem Valkey-Container ab, der im selben Compose-Projekt läuft.
4. Bei Erfolg reicht `oauth2-proxy` den Request an die eyeshare-App auf
   Port `8080` weiter und ergänzt `X-Forwarded-Email`, `X-Forwarded-User`
   und `X-Forwarded-Groups`.
5. Die App liest diese Header, entscheidet anhand
   `EYESHARE_ADMIN_GROUP_IDS`, ob der Aufrufer Admin ist, und rendert die
   Seite oder liefert die Datei aus.
6. Dateien liegen im Docker-Volume `/data/files`.

## Middleware-Stack

Requests durchlaufen in dieser Reihenfolge:

1. **`ProxyAuthMiddleware`** — lehnt Requests ohne `X-Forwarded-Email` und
   ohne `X-Forwarded-User` mit `401` ab. Defense-in-Depth, falls der Proxy
   umgangen wird. `/healthz` ist ausgenommen.
2. **`LanguageMiddleware`** — liest das Cookie `eyeshare-lang` und setzt den
   ContextVar für die i18n-Helper.
3. **`SecurityHeadersMiddleware`** — setzt CSP, `X-Frame-Options`,
   `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy` und
   `Cache-Control`.
4. **`CSRFMiddleware`** — für state-verändernde Methoden
   (POST/PUT/DELETE/PATCH) muss der `Origin`-Header zum `Host` passen.
   `urllib.parse.urlparse` vermeidet Parsing-Edge-Cases.

## Vertrauensgrenze

Die App hat außer dem Proxy keine weitere Authentifizierungsebene. Wenn
jemand den Container auf Port `8080` direkt erreicht und den Proxy umgeht,
lehnt `ProxyAuthMiddleware` den Request ab — aber das ist Backstop, nicht
Hauptschutz. Der App-Container gehört auf kein extern geroutetes
Netzwerk.
