# gpt-cli

**Rust-first** ChatGPT terminal client. Workspace root `Cargo.toml` → `crates/gpt`, `gpt-core`, `gpt-pow`.

`cargo build --release -p gpt-cli` → `target/release/gpt` · `./install.sh` copies payload to `~/.config/gpt-cli`.

## Before changes

```bash
cargo build -p gpt-cli
make test
```

Prefer new features in **Rust** (`crates/gpt-core`). Python is legacy only.

## Secrets

Never commit: `creds.json`, `tokens.json`, `.env`, bundles. Only `~/.chatgpt/`.