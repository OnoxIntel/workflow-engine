#!/usr/bin/env bash
set -euo pipefail

# Start the full stack (API, worker, PostgreSQL, Redis, frontend)
docker compose up --build
