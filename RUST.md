# Rust engine (`gpt-cli` 0.7+)

ChatGPT web client ships entirely from this workspace:

| Crate | Role |
|-------|------|
| `crates/gpt` | `gpt` binary — CLI, doctor, sync |
| `crates/gpt-core` | Credentials, HTTP API, SSE, thread resume |
| `crates/gpt-pow` | Proof-of-work (MIT, from jerlendds/gpty) |
| `crates/gpt-cdp` | Chrome CDP → `~/.chatgpt/creds.json` |
| `crates/gpt-harness` | Workspace agent JSON tool loop |

## Build

```bash
cargo build --release -p gpt-cli
install -m 755 target/release/gpt ~/bin/gpt
```

Or `make rust-install` / `./install.sh`.

## Commands (Rust)

| Command | Notes |
|---------|--------|
| `gpt` / `gpt chat` | Line REPL (`/paste`, images) · `GPT_TUI=1` adds Ctrl+V |
| `gpt agent` | Harness (`list_files`, `read_file`, `shell`) |
| `gpt sync` | `--no-reload`, `--sniff-send`, `--wait`, `--auto` |
| `gpt doctor` | Creds, CDP, Herdr, repo secret scan |
| `gpt list` | Recent conversations |
| `gpt send '…'` | New or resumed thread (`--conversation-id`) |
| `gpt probe` | Version + CDP |

Legacy: `GPT_LEGACY=1 gpt agent` (Python Textual), `gpt env`, `gpt layout`, `gpt cli`.

## Credentials

`~/.chatgpt/creds.json` — `auth`, `cookie`, sentinel `chatreq` / `turnstile` / `proof` from `gpt sync` (Chrome on `127.0.0.1:9222`).

## gpty fork

**[dnorio/gpty](https://github.com/dnorio/gpty)** is deprecated for product work. Do not treat it as the engine.