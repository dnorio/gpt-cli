# Changelog

## [0.6.0] - 2026-12-25

### Added
- Rust workspace: `gpt-core` (API client), `gpt-pow` (PoW), `gpt` binary.
- Default `gpt` / `gpt chat`: Rust REPL; `gpt list`, `gpt send`.
- [RUST.md](RUST.md) — engine docs; **dnorio/gpty** fork deprecated for product work.

### Changed
- No PyPI/uv **gpty** install in `install-release.sh`.
- Workspace agent harness: Rust port in progress — `GPT_LEGACY=1 gpt agent` for Python.

### Notes
- CDP sync, Herdr layout, doctor still use legacy Python scripts until ported.

## [0.5.0] - 2026-12-25

English public release, Herdr integration, Rust launcher (delegated to Python).

[0.6.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.6.0
[0.5.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.5.0