# gpt-cli

**Native Rust** terminal client for ChatGPT web (Plus/Pro session on chatgpt.com).

> Unofficial — not affiliated with OpenAI. Credentials stay on your machine (`~/.chatgpt/creds.json`).

## Engine

All product code is in this repository:

- **`crates/gpt-core`** — HTTP API, credentials, streaming, thread resume  
- **`crates/gpt-cdp`** — Chrome CDP credential capture  
- **`crates/gpt-harness`** — workspace agent (JSON tools)  
- **`crates/gpt-pow`** — proof-of-work (MIT, derived from jerlendds/gpty)  
- **`crates/gpt`** — `gpt` binary  

See [RUST.md](RUST.md) and [AGENTS.md](AGENTS.md). Python at repo root is **legacy** (Herdr IPC, `GPT_LEGACY=1` Textual harness).

## Install

```bash
curl -fsSL https://github.com/dnorio/gpt-cli/releases/latest/download/install-release.sh | bash
```

Dev:

```bash
git clone https://github.com/dnorio/gpt-cli.git
cd gpt-cli && cargo build --release -p gpt-cli && ./install.sh
```

## Usage

```bash
gpt sync          # creds from Chrome CDP :9222 (--sniff-send after a manual message if needed)
gpt               # chat REPL (default)
gpt agent         # workspace harness (Rust; GPT_LEGACY=1 for Python TUI)
gpt list          # conversations
gpt send 'hi'     # one-shot (needs sentinel bundle from sync)
gpt doctor        # creds, CDP, Herdr, repo checks
```

Requires a logged-in **chatgpt.com** tab in Chrome with remote debugging on `127.0.0.1:9222`.

## Development

```bash
make rust-install
make test          # Python regression tests for legacy payload
cargo test -p gpt-core
```

## License

MIT — see [LICENSE](LICENSE).