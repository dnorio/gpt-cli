# gpt-cli

**Native Rust** terminal client for ChatGPT web (Plus/Pro session on chatgpt.com).

> Unofficial — not affiliated with OpenAI. Credentials stay on your machine (`~/.chatgpt/creds.json`).

## Engine

All product code is in this repository:

- **`crates/gpt-core`** — HTTP API, credentials, streaming replies  
- **`crates/gpt-pow`** — proof-of-work (MIT, derived from jerlendds/gpty)  
- **`crates/gpt`** — `gpt` binary  

See [RUST.md](RUST.md). Python under the repo root is **legacy** (CDP sync, Herdr helpers, optional `GPT_LEGACY=1` harness).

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
gpt sync          # refresh session from Chrome CDP :9222 (legacy script until Rust CDP lands)
gpt               # Rust chat REPL (default)
gpt list          # conversations
gpt send 'hi'     # one-shot (new chat; needs fresh sentinel bundle from sync)
gpt doctor        # health (legacy)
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