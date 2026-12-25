# Changelog

All notable changes to **gpt-cli** are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.5.0] - 2026-12-25

### Added
- Rust `gpt` launcher (`rust/gpt`): subcommands, CDP `probe`, delegates TUI/agent to Python payload.
- GitHub Actions: pytest/ruff CI and release tarballs (`install-release.sh`) for Linux/macOS (x86_64, aarch64).
- `gpt doctor` with optional `GPT_DOCTOR_STRICT` for CDP/Herdr/credential warnings.
- Herdr integration docs, layout helper, and `dnorio.chatgpt-web` plugin packaging.
- English user-facing copy across CLI, docs, and install scripts.

### Changed
- Default entry: workspace agent harness; `gpt chat` for chat-only TUI.
- Credentials only in `~/.chatgpt/creds.json`; optional `GPT_ZERO_CONV_ID` via local `env.sh`.
- Public repository hygiene: LICENSE, SECURITY.md, CONTRIBUTING.md; no secrets in git.

### Notes
- Engine remains **[gpty](https://github.com/jerlendds/gpty)** (Python + Rust PoW upstream). This repo wraps and patches it.

[0.5.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.5.0