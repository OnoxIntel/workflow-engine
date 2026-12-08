#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Stop the stack
docker compose down
