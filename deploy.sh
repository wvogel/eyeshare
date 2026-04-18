#!/usr/bin/env bash
set -euo pipefail

cd "$DEPLOY_PATH"
git fetch origin main
git reset --hard origin/main

# App container runs as UID 1000 — make sure the data volume is writable.
mkdir -p ./data/files
chown -R 1000:1000 ./data

docker compose down --remove-orphans
docker compose build --no-cache
docker compose up -d --remove-orphans