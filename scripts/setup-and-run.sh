#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Check Docker, install if missing (Ubuntu/Debian), then start the system.

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker not found. Installing..."
  sudo ./scripts/install-docker.sh
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker is installed but the daemon is not running."
  echo "Start it with: sudo systemctl start docker"
  exit 1
fi

echo "Docker is ready. Starting the system..."
docker compose up --build -d --scale worker=3

echo ""
echo "System started."
echo "UI:  http://localhost:3000"
echo "API: http://localhost:8000/health"
echo ""
echo "To view logs: docker compose logs -f"
echo "To stop:      ./scripts/stop.sh"
