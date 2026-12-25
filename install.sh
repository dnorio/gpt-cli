#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
CFG="${HOME}/.config/gpt-cli"
BIN="${HOME}/bin"

mkdir -p "$CFG" "$BIN"
if [[ ! -f "$CFG/env.sh" && -f "$ROOT/env.sh.example" ]]; then
  install -m 600 "$ROOT/env.sh.example" "$CFG/env.sh"
fi
rsync -a --delete \
  --exclude '.git' \
  --exclude 'bin' \
  --exclude 'tests' \
  --exclude '.venv' \
  --exclude 'pyproject.toml' \
  --exclude 'README.md' \
  --exclude 'install.sh' \
  --exclude 'Makefile' \
  --exclude 'env.sh.example' \
  --exclude '.gitignore' \
  "$ROOT/" "$CFG/"

# User env.sh is not removed (rsync --delete keeps existing env.sh)

if [[ -x "$ROOT/target/release/gpt" ]]; then
  install -m 755 "$ROOT/target/release/gpt" "$BIN/gpt"
elif command -v cargo >/dev/null 2>&1 && [[ -f "$ROOT/Cargo.toml" ]]; then
  (cd "$ROOT" && cargo build --release -p gpt-cli)
  install -m 755 "$ROOT/target/release/gpt" "$BIN/gpt"
else
  install -m 755 "$ROOT/bin/gpt" "$BIN/gpt"
fi
for f in gpt-kill gpt-restart _gpt-exec.sh; do
  [[ -f "$ROOT/bin/$f" ]] && install -m 755 "$ROOT/bin/$f" "$BIN/$f"
done

VER="$(cat "$ROOT/VERSION")"
echo "gpt-cli ${VER} → $CFG + $BIN/gpt"
if [[ -x "$BIN/gpt" ]]; then
  got="$("$BIN/gpt" --version 2>/dev/null | awk '{print $NF}')"
  if [[ -n "$got" && "$got" != "$VER" ]]; then
    echo "warning: $BIN/gpt reports $got (expected $VER) — reinstall from $ROOT" >&2
  fi
fi
ENV_SH="$CFG/env.sh"
if [[ -f "$ENV_SH" ]] && ! grep -q '^export GPT_TUI=' "$ENV_SH" 2>/dev/null; then
  printf '\n# Rust TUI: off in Herdr (paste breaks). Use /paste or GPT_TUI=force\nexport GPT_TUI=1\n' >>"$ENV_SH"
  echo "appended GPT_TUI=1 to $ENV_SH"
fi