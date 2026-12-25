#!/usr/bin/env bash
set -euo pipefail
export PATH="${HOME}/bin:${PATH}"
PANE="$(python3 -c "import sys; sys.path.insert(0,'${HOME}/.config/gpt-cli'); from herdr_ipc import pick_chatgpt_pane; print(pick_chatgpt_pane() or '')")"
[[ -n "$PANE" ]] || { echo "Sem painel ChatGPT"; exit 1; }
herdr agent focus chatgpt 2>/dev/null || true
herdr pane run "$PANE" gpt chat