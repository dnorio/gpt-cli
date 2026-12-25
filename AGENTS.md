# gpt-cli

- **gpty** = https://github.com/dnorio/gpty (jerlendds fork), ChatGPT web engine.
- **gpt-cli** = this repo: `bin/gpt`, patches, Herdr, CDP sync, tests.

`./install.sh` → `~/.config/gpt-cli` + `~/bin/gpt`.

## Before changes

```bash
make test
```

Required: `test_regression_shell.py`, `test_repo_security.py`, `test_harness_argv.py`, `test_gpty_patches.py` (when gpty is installed).

## Secrets

Never commit: `creds.json`, `tokens.json`, `.env`, chatreq/proof bundles. Only `~/.chatgpt/`.

Integration: `gpt_integrations.py` (CDP + Herdr). Do not duplicate logic in the doctor.