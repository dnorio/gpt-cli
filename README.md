# gpt-cli

Terminal integration for [gpty](https://github.com/dnorio/gpty): command **`gpt`**, Textual UX patches, optional [Herdr](https://github.com/herdr/herdr) layout, and Chrome CDP credential sync.

> Unofficial client — not affiliated with OpenAI. Uses the same web session as chatgpt.com; keep credentials on your machine only.

## Stack

| Piece | Role |
|-------|------|
| [dnorio/gpty](https://github.com/dnorio/gpty) | ChatGPT web client (fork of [jerlendds/gpty](https://github.com/jerlendds/gpty)) |
| **gpt-cli** | `bin/gpt`, `gpty_*_enhance`, Herdr IPC, `gpt-sync-cdp`, `harness/SYSTEM.md` |

Credentials: **`~/.chatgpt/creds.json`** only (mode `600`) — never in this repository.

## Install

**Usuário (binário + payload):**

```bash
curl -fsSL https://github.com/dnorio/gpt-cli/releases/latest/download/install-release.sh | bash
cp ~/.config/gpt-cli/env.sh.example ~/.config/gpt-cli/env.sh 2>/dev/null || true
```

**Dev (clone):**

```bash
git clone https://github.com/dnorio/gpt-cli.git
cd gpt-cli && make rust-install && ./install.sh
```

O launcher **`gpt`** é Rust (`rust/gpt`); TUI/agente ainda rodam **gpty** (Python). Motor: [jerlendds/gpty](https://github.com/jerlendds/gpty) releases ou fork [dnorio/gpty](https://github.com/dnorio/gpty) (sync upstream).

Requires Chrome CDP `127.0.0.1:9222`, Python 3.10+ com gpty, Node 22+ e Chromium (requisitos gpty).

## Commands

| Command | Action |
|---------|--------|
| `gpt` | Agent in `GPT_WORKSPACE` (default `~/projects`) |
| `gpt chat` | Chat TUI only |
| `gpt sync` | Refresh session from CDP |
| `gpt doctor` | Health check (`GPT_DOCTOR_STRICT=1` for CDP/Herdr/creds) |
| `gpt restart` | Herdr panel recovery |

`GPT_AUTO_SYNC=1` (default): background CDP sync when the token bundle is stale.

Optional: `GPT_ZERO_CONV_ID` when using `GPT_THREAD=zero`.

## Development

```bash
make test
make doctor
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE). gpty upstream is MIT (jerlendds).