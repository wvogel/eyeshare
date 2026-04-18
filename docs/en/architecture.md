# Architecture

![architecture](../diagrams/architecture.en.svg)

eyeshare is a small FastAPI application that is **only safe to run behind an
authenticating reverse proxy** (`oauth2-proxy` by default). The application
trusts HTTP headers populated by that proxy to identify the user.

## Request flow

1. The browser reaches the public reverse proxy over HTTPS.
2. The reverse proxy forwards the request to `oauth2-proxy` inside the
   container network.
3. `oauth2-proxy` authenticates the user via an external OIDC provider
   (Entra ID, Keycloak, Google, …) and keeps the session in a Valkey
   container that runs inside the same compose project.
4. On success, `oauth2-proxy` forwards the request to the eyeshare app on
   port `8080`, adding `X-Forwarded-Email`, `X-Forwarded-User`, and
   `X-Forwarded-Groups`.
5. The app reads those headers, decides whether the caller is an admin
   (`EYESHARE_ADMIN_GROUP_IDS`), and renders the page or serves the file.
6. Files live in the `/data/files` Docker volume.

## Middleware stack

Requests pass through, in order:

1. **`ProxyAuthMiddleware`** — rejects requests that lack both
   `X-Forwarded-Email` and `X-Forwarded-User` with `401`. Defense-in-depth
   against bypassing the proxy. `/healthz` is exempt.
2. **`LanguageMiddleware`** — reads `eyeshare-lang` cookie, sets the
   contextvar used by the i18n helpers.
3. **`SecurityHeadersMiddleware`** — applies CSP, `X-Frame-Options`,
   `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`,
   `Cache-Control`.
4. **`CSRFMiddleware`** — for state-changing methods (POST/PUT/DELETE/PATCH),
   requires an `Origin` header matching `Host`. Uses `urllib.parse.urlparse`
   to avoid string-splitting edge cases.

## Trust boundary

The app has no other authentication layer beyond the proxy. If someone can
reach the container on port `8080` directly and the proxy is bypassed,
`ProxyAuthMiddleware` will refuse the request — but this is a backstop, not
a primary control. Keep the app container off any externally routed network.
