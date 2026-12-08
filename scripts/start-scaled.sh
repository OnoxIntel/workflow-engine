#!/usr/bin/env bash
set -euo pipefail

# Start the stack with 3 workers
docker compose up --build --scale worker=3
