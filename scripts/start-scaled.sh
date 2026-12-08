#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Start the stack with 3 workers
docker compose up --build --scale worker=3
