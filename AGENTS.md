# AGENTS.md — gpt-cli

**Canonical repo:** [dnorio/gpt-cli](https://github.com/dnorio/gpt-cli). **Rust-first** ChatGPT web terminal client. English in commits, changelogs, UI strings, and public docs.

## Version (keep in sync)

| File | Field |
|------|--------|
| `/VERSION` | single line `X.Y.Z` |
| `crates/gpt/Cargo.toml` | `package.version` (binary; must match `/VERSION`) |
| `CHANGELOG.md` | `## [X.Y.Z]` at top |

Workspace library crates (`gpt-core`, `gpt-pow`, `gpt-cdp`, `gpt-harness`) use `version.workspace` (= `/VERSION`); bump together on release.

**After meaningful work:** commit **and push** `main` in the **same** turn (do not ask “want push?”).

## Layout

```
Cargo.toml              workspace
VERSION                 release tag source of truth (with crates/gpt)
crates/gpt              `gpt` binary — CLI, doctor, sync wiring
crates/gpt-core         creds, HTTP client, SSE, thread resume
crates/gpt-pow          PoW (MIT, from upstream gpty)
crates/gpt-cdp          Chrome CDP credential capture
crates/gpt-harness      workspace JSON tool loop (`gpt agent`)
harness/SYSTEM.md       harness protocol (do not gut)
```

Python at repo root: **legacy** only — Herdr IPC, `GPT_LEGACY=1` Textual harness, `gpt env` Herdr vars until ported.

## Before you ship

```bash
cargo build --release -p gpt-cli
make test
```

Install path: `target/release/gpt` → `~/bin/gpt` via `./install.sh`.

## Secrets (hard fail)

Never commit or log: `creds.json`, `tokens.json`, `.env`, auth-server tokens, captured bundles. Credentials live only under `~/.chatgpt/` on the operator machine.

## Commands (Rust hot path)

| Command | Implementation |
|---------|----------------|
| default / `chat` | Line REPL; `GPT_TUI=1` → ratatui (`tui.rs`) |
| `agent` / `harness` | `gpt-harness` (TTY); `GPT_LEGACY=1` → Python gpty |
| `sync` | `gpt-cdp` |
| `doctor` / `check` | `doctor.rs` |
| `list`, `send`, `probe` | `gpt-core` |

Still shell/Python: `layout`, `kill`, `restart`, `go`, `herdr`, `cli` (legacy gpty). `gpt env` is Rust (Herdr status); `--register` is best-effort via `herdr` CLI.

## Harness rules

- Model speaks **one JSON object** per turn (`tool` / `text` / `done`) — see `harness/SYSTEM.md`.
- Tools run **only** under `GPT_WORKSPACE` (default `~/projects`).
- Do not reintroduce Python on sync/doctor/agent default path without explicit user request.

## Relation to gpty

Product engine is **here**, not `dnorio/gpty`. Fork is archived/reference; PoW is vendored in `gpt-pow`.

## Open engineering (not blockers)

- Ratatui harness TUI (`gpt agent` still line REPL)
- Rust auth server + `www/`
- Automatic sentinel refresh / Node challenge without CDP bundle
- Richer SSE (`v` patches), context compaction in harness