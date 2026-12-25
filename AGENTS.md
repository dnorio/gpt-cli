# gpt-cli

- **gpty** = https://github.com/dnorio/gpty (fork jerlendds), motor ChatGPT web.
- **gpt-cli** = este repo: `bin/gpt`, patches, Herdr, CDP, testes.

`./install.sh` → `~/.config/gpt-cli` + `~/bin/gpt`.

## Antes de mudar

```bash
make test
```

Obrigatório: `test_regression_shell.py`, `test_repo_security.py`, `test_harness_argv.py`, `test_gpty_patches.py` (se gpty instalado).

## Secrets

Nunca commitar: `creds.json`, `tokens.json`, `.env`, bundles chatreq/proof. Só `~/.chatgpt/`.

Integração: `gpt_integrations.py` (CDP + Herdr). Não duplicar lógica no doctor.