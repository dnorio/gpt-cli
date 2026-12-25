# Changelog

## [0.7.5] - 2026-12-25

### Fixed
- **Herdr pane:** no raw TUI (`TERM_PROGRAM=herdr`) — line REPL + terminal paste drain.
- Binary loads `~/.config/gpt-cli/env.sh` on start (panes without `source`).
- TUI: F2 / Shift+Insert paste; `/paste` for multiline prompts.

## [0.7.4] - 2026-12-25

### Fixed
- Clipboard: `arboard` first (WSL/X11/Wayland), xclip/wl-paste fallback.
- `install.sh` installs Rust `gpt` and sets `GPT_TUI=1` in `~/.config/gpt-cli/env.sh`.

## [0.7.3] - 2026-12-25

### Added
- Clipboard paste: `Ctrl+V` + bracketed paste in `GPT_TUI=1` chat; `/paste` in REPL/TUI.
- Image upload via `[!!path]` markers (clipboard image → temp file → ChatGPT file API).

### Notes
- Needs `wl-paste` (Wayland) or `xclip` (X11). WSL: install `xclip`, use `export DISPLAY=:0` or `/paste`.

## [0.7.2] - 2026-12-25

### Fixed
- CI: ruff on `test_rust_cli.py`, Rust job + release `mkdir dist`.
- `make test` / GHA build `gpt` before pytest CLI regression.

## [0.7.1] - 2026-12-25

### Added
- Ratatui chat (`GPT_TUI=1`); line REPL default (no raw-mode hang in agents/WSL).
- `gpt-core` creds tests + `tests/test_rust_cli.py` dry-run/doctor regression.

### Fixed
- TUI: `/list` and sends off UI thread; capped log redraw; compile fix in REPL.

## [0.7.0] - 2026-12-25

### Added
- `gpt-cdp`: Chrome CDP credential capture (`gpt sync` Rust, flags `--no-reload`, `--sniff-send`, `--wait`, `--auto`).
- `gpt-harness`: workspace JSON tool loop (`gpt agent` default, `list_files` / `read_file` / `shell`).
- Rust `gpt doctor`: creds, CDP, Herdr, repo secret scan (no gpty CSS probe).
- `gpt-core`: `headers_to_creds`, `save_credentials`, thread resume via `conversation_id`.

### Changed
- `gpt sync` / `gpt doctor` / `gpt agent` no longer spawn Python on the hot path.
- `GPT_LEGACY=1 gpt agent` still uses Python harness + Textual TUI.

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

[0.7.5]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.5
[0.7.4]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.4
[0.7.3]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.3
[0.7.2]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.2
[0.7.1]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.1
[0.7.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.7.0
[0.6.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.6.0
[0.5.0]: https://github.com/dnorio/gpt-cli/releases/tag/v0.5.0