# Security Policy

## Supported versions

Only the most recent minor release receives security updates. If you deploy
eyeshare, please stay on the latest `1.x` release and update promptly when
we publish a new version.

| Version | Supported |
|---------|-----------|
| 1.x     | ✅        |
| < 1.0   | ❌        |

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private vulnerability reporting:
**[Report a vulnerability](https://github.com/wvogel/eyeshare/security/advisories/new)**.

This opens a private security advisory only the maintainers can see. Include:

1. A description of the issue and the affected component.
2. Steps to reproduce (proof-of-concept, curl commands, sample input).
3. The impact you believe this has (data disclosure, privilege escalation,
   remote code execution, etc.).
4. Any suggested mitigation if you have one.

You can expect:

- An acknowledgement within **72 hours**.
- A first assessment and severity classification within **7 days**.
- Coordinated disclosure: a fix landed before public disclosure, credit in the
  changelog if you want it.

## Threat model & assumptions

eyeshare is designed to run **exclusively behind an authenticating reverse
proxy** (e.g. `oauth2-proxy`) that populates the following request headers:

- `X-Forwarded-Email` / `X-Auth-Request-Email`
- `X-Forwarded-User`
- `X-Forwarded-Groups`

The application trusts these headers as ground truth for identity and
authorization. If the app is reachable directly (bypassing the proxy), an
attacker can spoof any identity or group membership.

The `ProxyAuthMiddleware` refuses requests that lack auth headers as
defense-in-depth, but this is **not** a substitute for proper network
segmentation. Never expose the app container port outside the proxy.

## Known limitations

- **No per-user partitioning.** Every authenticated user sees every file
  served by a given instance. Use separate instances with separate group
  membership for segregation.
- **No rate limiting.** There is no built-in throttling for file listings,
  uploads, or admin operations. Rely on the reverse proxy for rate limits if
  you need them.
- **CSP with `unsafe-inline`.** The current templates use inline event
  handlers and inline scripts for theme bootstrapping. This is a known
  hardening opportunity tracked in the issue tracker.
- **No virus scanning.** Uploaded files are stored as-is. Add a scanning
  layer (ClamAV sidecar, for example) if your threat model requires it.

## Hardening checklist for operators

When deploying eyeshare:

- [ ] Serve the app only through `oauth2-proxy` with HTTPS on the outside.
- [ ] Pin the `oauth2-proxy` image to a specific release, not `:latest`.
- [ ] Restrict `EYESHARE_ADMIN_GROUP_IDS` to a small, trusted OIDC group.
- [ ] Set `OAUTH2_PROXY_COOKIE_SECURE=true` and `OAUTH2_PROXY_COOKIE_SAMESITE=lax`.
- [ ] Mount `data/files/` on a volume with predictable ownership (UID 1000)
      and back it up regularly.
- [ ] Monitor the container logs — admin operations include the acting user.
- [ ] Keep dependencies up to date (the included `renovate.json` helps).
