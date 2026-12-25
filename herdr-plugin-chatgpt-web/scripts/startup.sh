#!/usr/bin/env bash
# Herdr server startup: sync + abre painel ChatGPT uma vez por boot.
set -euo pipefail
CLI="$(cd "$(dirname "$0")/../.." && pwd)"
exec python3 "$CLI/gpt-autobootstrap.py" --quiet