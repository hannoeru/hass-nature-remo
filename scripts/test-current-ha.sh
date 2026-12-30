#!/usr/bin/env bash
# Run the tests on a Home Assistant release newer than the locked minimum.
set -euo pipefail

cd "$(dirname "$0")/.."

uv run --isolated --no-project --python 3.14 --with pytest-homeassistant==2026.12.4 \
  pytest -p no:respx "$@"
