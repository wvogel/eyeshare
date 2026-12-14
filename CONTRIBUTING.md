# Contributing to eyeshare

Thanks for your interest in contributing. This guide covers the practical
essentials. By participating you agree to abide by the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to contribute

- **Report bugs** — open an issue with reproduction steps and the expected
  vs. actual behaviour.
- **Suggest features** — open an issue describing the use case first. Small
  targeted features are easier to land than large architectural changes.
- **Fix bugs or build features** — claim an open issue or discuss your plan
  in an issue before writing code for anything non-trivial.
- **Improve documentation** — corrections and clarifications are always
  welcome; both `en/` and `de/` should stay in sync.
- **Report security vulnerabilities** — please follow [SECURITY.md](SECURITY.md)
  instead of opening a public issue.

## Development setup

Requirements: Python 3.12+, Docker + Docker Compose, `git`.

```bash
git clone https://github.com/wvogel/eyeshare.git
cd eyeshare

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env                          # adjust as needed
cp oauth2-proxy.env.example oauth2-proxy.env  # fill in OIDC credentials
```

Run the test suite:

```bash
pytest
```

Run the linter:

```bash
ruff check .
```

Run the full stack locally:

```bash
docker compose up --build
```

## Coding conventions

- **Python:** type hints where they aid understanding, `ruff` for style.
- **Shell/HTML/CSS/JS:** two-space indentation, LF line endings (enforced
  via `.editorconfig`).
- **Imports:** sorted (ruff handles this).
- **Commits:** small, focused, present-tense imperative subject line. The
  body should answer *why*, not *what*.
- **No hidden dependencies:** do not add runtime packages without pinning
  them in `requirements.txt`.
- **Security-sensitive code** (anything touching auth headers, file paths,
  uploads, templates) requires a matching test. See `tests/` for patterns.

## Pull request checklist

Before opening an MR:

- [ ] `ruff check .` passes.
- [ ] `pytest` passes.
- [ ] `CHANGELOG.md` has an entry under `[Unreleased]`.
- [ ] User-visible strings are present in both `app/i18n/de.json` and
      `app/i18n/en.json`.
- [ ] If you changed configuration: `.env.example` and the docs in
      `docs/en/` and `docs/de/` are updated.
- [ ] If you changed the architecture: the diagram in `docs/diagrams/`
      is updated **and the PNGs regenerated from the SVGs**. The SVG is the
      source of truth; PNGs exist for renderers that do not display SVG and
      must be committed alongside. Run `make diagrams` after any SVG edit.

## Release process

1. Update `CHANGELOG.md`: move `[Unreleased]` entries into a new version
   section with today's date.
2. Bump `APP_VERSION` in `app/config.py`.
3. Tag the release: `git tag -a vX.Y.Z -m "vX.Y.Z"` and push the tag.

> The `.gitlab-ci.yml` shipped in this repo is wired up for the maintainer's
> own deployments (lint + tests; on a release tag an image build and a webhook
> fan-out). For your own fork you can keep the `lint` and `test` jobs and
> replace the `build` and `deploy` stages
> with whatever fits your setup, or remove the file entirely if you deploy
> by other means.
