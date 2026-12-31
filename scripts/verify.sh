#!/usr/bin/env bash
# Prove the Nature Remo integration on the minimum and the latest Home Assistant.
set -euo pipefail

cd "$(dirname "$0")/.."

for group in ha-minimum ha-latest; do
  echo "== $group"
  uv sync --locked --no-default-groups --group dev --group "$group"
  uv run --no-sync ruff check
  uv run --no-sync ruff format --check
  uv run --no-sync mypy -p custom_components.nature_remo
  uv run --no-sync pytest --cov
done
