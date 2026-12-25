#!/usr/bin/env bash
# Herdr server startup: sync + open ChatGPT pane once per boot.
set -euo pipefail
CLI="$(cd "$(dirname "$0")/../.." && pwd)"
exec python3 "$CLI/gpt-autobootstrap.py" --quiet