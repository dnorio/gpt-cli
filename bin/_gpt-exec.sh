#!/usr/bin/env bash
_gpt_creds() {
  # shellcheck source=/dev/null
  [[ -f "${HOME}/.config/gpt-cli/env.sh" ]] && source "${HOME}/.config/gpt-cli/env.sh"
  local CREDS="${CHATGPT_CREDENTIALS:-${HOME}/.chatgpt/creds.json}"
  if [[ ! -f "$CREDS" ]]; then
    echo "Sem credenciais: $CREDS — rode gpt-auth" >&2
    return 1
  fi
  printf '%s' "$CREDS"
}

_gpt_py() {
  # shellcheck source=/dev/null
  [[ -f "${HOME}/.config/gpt-cli/env.sh" ]] && source "${HOME}/.config/gpt-cli/env.sh"
  if [[ ! -x "${GPT_PYTHON:-}" ]]; then
    echo "GPT_PYTHON não encontrado — reinstale gpt (install.sh)" >&2
    return 1
  fi
  printf '%s' "$GPT_PYTHON"
}

_gpt_token_args() {
  local CREDS="$1" helper="${HOME}/.config/gpt-cli/gpt_tokens.py"
  local out
  out=$(python3 "$helper" argv "$CREDS" 2>/dev/null || true)
  if [[ -n "$out" ]]; then
    printf '%s' "$out"
  fi
}

_gpt_env() {
  export HTTPS_PROXY="${GPT_HTTPS_PROXY:-}"
  export HTTP_PROXY="${GPT_HTTP_PROXY:-}"
  export https_proxy="${GPT_HTTPS_PROXY:-}"
  export http_proxy="${GPT_HTTP_PROXY:-}"
  export CHATGPT_CHROMIUM="${CHATGPT_CHROMIUM:-/usr/bin/google-chrome}"
  export NO_COLOR=1
  export TERM="${TERM:-xterm-256color}"
}

_gpt_run() {
  set -euo pipefail
  local CREDS PY tok=()
  CREDS="$(_gpt_creds)" || exit 1
  PY="$(_gpt_py)" || exit 1
  _gpt_env
  read -r -a tok < <(_gpt_token_args "$CREDS" || true)
  "$PY" -m gpty.main --credentials "$CREDS" "${tok[@]}" "$@"
}

_gpt_exec() {
  set -euo pipefail
  local CREDS PY tok=()
  CREDS="$(_gpt_creds)" || exit 1
  PY="$(_gpt_py)" || exit 1
  _gpt_env
  read -r -a tok < <(_gpt_token_args "$CREDS" || true)
  exec "$PY" -m gpty.main --credentials "$CREDS" "${tok[@]}" "$@"
}

# Sem Rich/Mermaid ASCII: stdout não pode ser TTY. Sem log "Loading credentials" no stderr.
_gpt_plain_send() {
  local tmp err code CREDS PY tok=()
  CREDS="$(_gpt_creds)" || exit 1
  PY="$(_gpt_py)" || exit 1
  _gpt_env
  read -r -a tok < <(_gpt_token_args "$CREDS" || true)
  tmp=$(mktemp)
  err=$(mktemp)
  trap 'rm -f "$tmp" "$err"' RETURN
  set +e
  local model=()
  if [[ -n "${GPT_MODEL:-}" ]]; then
    model=(--model "$GPT_MODEL")
  fi
  if command -v timeout >/dev/null 2>&1; then
    timeout --foreground -k 5 120 "$PY" -m gpty.main --credentials "$CREDS" "${model[@]}" "${tok[@]}" --no-images send "$@" >"$tmp" 2>"$err"
  else
    "$PY" -m gpty.main --credentials "$CREDS" "${model[@]}" "${tok[@]}" --no-images send "$@" >"$tmp" 2>"$err"
  fi
  code=$?
  set -e
  if [[ $code -eq 124 ]]; then
    echo "timeout send (120s) — gpt-kill" >&2
    pkill -TERM -f 'gpty\.main' 2>/dev/null || true
  fi
  if grep -q '^error:' "$err" 2>/dev/null; then
    grep '^error:' "$err" >&2
    return "$code"
  fi
  if [[ $code -ne 0 && ! -s "$tmp" ]]; then
    tail -5 "$err" >&2
    return "$code"
  fi
  cat "$tmp"
}