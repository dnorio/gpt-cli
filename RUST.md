# Rust engine (`gpt-cli` 0.6+)

**gpt-cli** is a standalone Rust project. The ChatGPT web client lives in this repo:

| Crate | Role |
|-------|------|
| `crates/gpt` | `gpt` binary (CLI) |
| `crates/gpt-core` | Credentials, HTTP API, SSE replies |
| `crates/gpt-pow` | Proof-of-work (ported from upstream gpty, MIT) |

## Build

```bash
cargo build --release -p gpt-cli
install -m 755 target/release/gpt ~/bin/gpt
```

Or `make rust-install` (Makefile points at `crates/gpt`).

## Commands (Rust)

| Command | Status |
|---------|--------|
| `gpt` / `gpt chat` | REPL (`gpt-core`) |
| `gpt list` | Thread titles |
| `gpt send '…'` | One-shot send (new chat; needs fresh CDP bundle) |
| `gpt probe` | Version + CDP |

## Still Python (temporary)

CDP sync, Herdr layout, doctor, workspace harness TUI — `GPT_LEGACY=1 gpt agent` until ported.

## Credentials

Same as before: `~/.chatgpt/creds.json` with `auth`, `cookie`, and sentinel fields from `gpt sync` (Chrome CDP).

## Relation to `dnorio/gpty`

The public **[dnorio/gpty](https://github.com/dnorio/gpty)** fork is **deprecated** for new work; do not sync jerlendds for product features. PoW code is vendored in `crates/gpt-pow` with attribution.