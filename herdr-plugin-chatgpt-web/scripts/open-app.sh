#!/usr/bin/env bash
set -euo pipefail
CLI="$(cd "$(dirname "$0")/../.." && pwd)"
exec python3 "$CLI/gpt-autobootstrap.py" --open-pane