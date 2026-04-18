# Configuration

All configuration is via environment variables. Application variables are
prefixed `EYESHARE_*`; `oauth2-proxy` uses `OAUTH2_PROXY_*`. `TZ` is a
standard Docker variable and stays unprefixed.

Copy `.env.example` to `.env` and adjust.

## Application (`.env`)

| Variable | Default | Description |
|---|---|---|
| `EYESHARE_TITLE` | `eyeshare` | Title in header, footer, and browser tab |
| `EYESHARE_OAUTH2_CONTAINER_NAME` | `oauth2-eyeshare` | Container name for oauth2-proxy (unique per instance) |
| `EYESHARE_FILES_ROOT` | `/data/files` | Storage path inside the container |
| `EYESHARE_MAX_UPLOAD_BYTES` | `524288000` | Maximum upload size in bytes (default 500 MB) |
| `EYESHARE_ADMIN_GROUP_IDS` | *(empty)* | Comma-separated OIDC group IDs that grant admin rights |
| `EYESHARE_LOGOUT_URL` | `/oauth2/sign_out` | URL of the logout endpoint |
| `EYESHARE_BRAND_LOGO_URL` | *(empty)* | Optional logo URL for the header |
| `EYESHARE_FOOTER_LINKS` | *(empty)* | Footer links formatted `Label1\|URL1,Label2\|URL2` |
| `EYESHARE_COPYRIGHT_TEXT` | *(empty)* | Copyright line in the footer |
| `TZ` | `Europe/Berlin` | Timezone (standard Docker variable) |

## OAuth2-Proxy (`oauth2-proxy.env`)

See [`oauth2-proxy.env.example`](../../oauth2-proxy.env.example) for the
complete list. The fields most commonly customised:

| Variable | Description |
|---|---|
| `OAUTH2_PROXY_CLIENT_ID` / `CLIENT_SECRET` | OIDC credentials from your provider |
| `OAUTH2_PROXY_OIDC_ISSUER_URL` | Provider issuer URL |
| `OAUTH2_PROXY_COOKIE_SECRET` | 32-character random string |
| `OAUTH2_PROXY_COOKIE_DOMAINS` / `WHITELIST_DOMAINS` | Your public domain |
| `OAUTH2_PROXY_REDIRECT_URL` | `https://<your-domain>/oauth2/callback` |
| `OAUTH2_PROXY_ALLOWED_GROUPS` | All OIDC group IDs permitted through the proxy |
| `OAUTH2_PROXY_UPSTREAMS` | `http://app:8080/` |

## Multiple instances on one host

Each deployment needs its own working directory, its own `.env`, its own
`oauth2-proxy.env`, and its own `EYESHARE_OAUTH2_CONTAINER_NAME` so that
container names stay unique. See the [Deployment](deployment.md) guide.
