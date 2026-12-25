#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_env.sh
source "$ROOT/scripts/_env.sh"
export GPT_THREAD=zero
export GPT_SKIP_BOOT=1
exec python3 "${HOME}/.config/gpt-cli/gpt-interactive.py"