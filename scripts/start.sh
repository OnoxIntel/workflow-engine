#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Start the full stack (API, worker, PostgreSQL, Redis, frontend)
docker compose up --build
