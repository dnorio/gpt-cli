#!/usr/bin/env bash
# Instala gpt-cli pré-compilado + instrui gpty (wheels upstream).
#
#   curl -fsSL https://github.com/dnorio/gpt-cli/releases/latest/download/install-release.sh | bash
#
# Env:
#   GPTY_REPO   default jerlendds/gpty — releases com wheels
#   GPT_VERSION tag vX.Y.Z ou latest
set -euo pipefail

GPTY_REPO="${GPTY_REPO:-jerlendds/gpty}"
GPT_VERSION="${GPT_VERSION:-latest}"
CFG="${HOME}/.config/gpt-cli"
BIN="${HOME}/bin"

die() { echo "error: $*" >&2; exit 1; }

arch() {
  local m u
  m="$(uname -m)"
  u="$(uname -s)"
  case "$u:$m" in
    Linux:x86_64) echo linux-x86_64 ;;
    Linux:aarch64|Linux:arm64) echo linux-aarch64 ;;
    Darwin:x86_64) echo macos-x86_64 ;;
    Darwin:arm64) echo macos-arm64 ;;
    *) die "plataforma não suportada: $u $m" ;;
  esac
}

latest_tag() {
  curl -fsSL "https://api.github.com/repos/dnorio/gpt-cli/releases/latest" \
    | sed -nE 's/.*"tag_name": "([^"]+)".*/\1/p' | head -1
}

main() {
  need=(curl tar python3)
  for c in "${need[@]}"; do command -v "$c" >/dev/null || die "falta $c"; done

  local plat ver url tgz root
  plat="$(arch)"
  if [ "$GPT_VERSION" = latest ]; then
    ver="$(latest_tag)"
  else
    ver="${GPT_VERSION#v}"
    ver="v${ver#v}"
  fi
  [ -n "$ver" ] || die "não achei release gpt-cli"
  url="https://github.com/dnorio/gpt-cli/releases/download/${ver}/gpt-cli-${ver#v}-${plat}.tar.gz"
  tgz="$(mktemp -t gpt-cli.XXXXXX.tar.gz)"
  echo "==> gpt-cli ${ver} (${plat})"
  curl -fsSL "$url" -o "$tgz" || die "download falhou: $url"
  root="$(mktemp -d)"
  tar -xzf "$tgz" -C "$root"
  mkdir -p "$CFG" "$BIN"
  rsync -a --delete "$root"/*/share/gpt-cli/ "$CFG/"
  install -m 755 "$root"/*/bin/gpt "$BIN/gpt"
  for f in _gpt-exec.sh gpt-kill gpt-restart; do
    [[ -f "$CFG/bin/$f" ]] && install -m 755 "$CFG/bin/$f" "$BIN/$f"
  done
  if [[ ! -f "$CFG/env.sh" && -f "$CFG/env.sh.example" ]]; then
    install -m 600 "$CFG/env.sh.example" "$CFG/env.sh"
  fi
  rm -rf "$root" "$tgz"

  if ! command -v uv >/dev/null 2>&1; then
    echo "==> uv não instalado — instale gpty manualmente: https://github.com/${GPTY_REPO}"
    echo "    payload em $CFG"
    return 0
  fi
  echo "==> gpty via uv (repo ${GPTY_REPO} releases)"
  curl -fsSL "https://github.com/${GPTY_REPO}/releases/latest/download/install.sh" \
    | bash -s -- -y || echo "aviso: install gpty falhou — rode manualmente"

  echo "pronto: $BIN/gpt · $CFG"
}

main "$@"