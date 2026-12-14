#!/usr/bin/env bash
set -euo pipefail

cd "$DEPLOY_PATH"
git fetch --tags --force origin main
git reset --hard origin/main

# App container runs as UID 1000 — make sure the data volumes are writable.
# Both bind-mount targets must exist *before* `compose up`: otherwise the Docker
# daemon creates the missing host dir as root, and uid 1000 cannot write the
# audit SQLite DB there (→ "unable to open database file").
mkdir -p ./data/files ./data/audit
chown -R 1000:1000 ./data

# EYESHARE_IMAGE names the repository the pipeline pushes a release's image to
# (registry/path, no tag), from the environment or .env. With it the image is
# pulled instead of built here; without it the server builds as before.
# docker-compose.yml always starts eyeshare:latest, so a manual
# `docker compose up -d` stays on the rolled-out release.
IMAGE="${EYESHARE_IMAGE:-$(sed -n 's/^EYESHARE_IMAGE=//p' .env 2>/dev/null | tail -n 1)}"
if [ -n "$IMAGE" ]; then
  # The latest release on main; images exist only for tags vX.Y.Z.
  RELEASE="$(git describe --tags --abbrev=0 --match 'v[0-9]*.[0-9]*.[0-9]*')"
  echo "[deploy] Pulling image ${IMAGE}:${RELEASE}..."
  # If the pull fails the rollout ends here, before anything is stopped.
  docker pull "${IMAGE}:${RELEASE}"
  docker tag "${IMAGE}:${RELEASE}" eyeshare:latest
  docker compose down --remove-orphans
  docker compose up -d --remove-orphans --no-build
  # Drop the images of earlier releases (one still used by another instance
  # on this host stays until that instance has rolled out too).
  # grep exits 1 when there is nothing to drop; that must not fail the rollout.
  docker images --format '{{.Repository}}:{{.Tag}}' --filter "reference=${IMAGE}" |
    { grep -v ":${RELEASE}\$" || true; } |
    while read -r old; do docker rmi "$old" >/dev/null 2>&1 || true; done
else
  echo "[deploy] Building image..."
  docker compose down --remove-orphans
  docker compose build --no-cache --pull
  docker compose up -d --remove-orphans
fi
