#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
[[ -f "${HOME}/.config/gpt-cli/env.sh" ]] && source "${HOME}/.config/gpt-cli/env.sh"
export PATH="${HOME}/bin:${PATH}"