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

# env.sh local do usuário não é apagado (--delete não inclui env.sh se veio do example)

if [[ -x "$ROOT/rust/gpt/target/release/gpt" ]]; then
  install -m 755 "$ROOT/rust/gpt/target/release/gpt" "$BIN/gpt"
elif command -v cargo >/dev/null 2>&1 && [[ -f "$ROOT/rust/gpt/Cargo.toml" ]]; then
  (cd "$ROOT/rust/gpt" && cargo build --release)
  install -m 755 "$ROOT/rust/gpt/target/release/gpt" "$BIN/gpt"
else
  install -m 755 "$ROOT/bin/gpt" "$BIN/gpt"
fi
for f in gpt-kill gpt-restart _gpt-exec.sh; do
  [[ -f "$ROOT/bin/$f" ]] && install -m 755 "$ROOT/bin/$f" "$BIN/$f"
done

echo "gpt-cli $(cat "$ROOT/VERSION") → $CFG + $BIN/gpt"