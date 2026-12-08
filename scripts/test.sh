#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Run lint, type checks, and tests
ruff check engine
mypy --config-file engine/mypy.ini --explicit-package-bases engine/app engine/handlers
python -m pytest -q engine/tests
