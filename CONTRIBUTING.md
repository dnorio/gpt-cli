# Contributing

1. Fork and branch from `main`.
2. `make test` must pass (`pytest` + `tests/test_repo_security.py`).
3. No credentials or machine-specific paths in commits.
4. User-facing copy: short, human Portuguese or English as appropriate — no placeholder “AI product” text.
5. PRs: what changed, how you tested.

Harness instructions for the model live in `harness/SYSTEM.md`; customize a local copy under `~/.config/gpt-cli` after `install.sh`, not secrets in git.