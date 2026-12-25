#!/usr/bin/env bash
set -euo pipefail
export GPT_SKIP_BOOT=1
export PATH="${HOME}/bin:${PATH}"
# shellcheck source=/dev/null
[[ -f "${HOME}/.config/gpt-cli/env.sh" ]] && source "${HOME}/.config/gpt-cli/env.sh"
unset GPT_PLAIN
cd "${HOME}/projects"

# Split estreito (<100 col) deixa o gpty em modo compacto — feio vs Codex.
cols="$(stty size 2>/dev/null | awk '{print $2}')"
if [[ -n "${cols}" && "${cols}" -lt 140 ]]; then
  python3 "${HOME}/.config/gpt-cli/herdr_layout.py" 2>/dev/null || true
fi

python3 "${HOME}/.config/gpt-cli/herdr_watchdog.py" start 2>/dev/null || true
python3 "${HOME}/.config/gpt-cli/herdr_ipc.py" register idle 2>/dev/null || true

exec python3 "${HOME}/.config/gpt-cli/gpt-harness-interactive.py"