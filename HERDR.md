# Herdr + ChatGPT + Grok

## Garantir tudo (use isso)

```bash
gpt herdr
# ou
gpt-herdr
```

Faz: plugin link · split ChatGPT (w1) · `herdr agent start` Grok · sync · watchdog · checa `herdr agent list`.

Esperado:

| Agente   | Painel típico |
|----------|----------------|
| chatgpt  | workspace **ChatGPT** (tela cheia — split estreito deixa gpty feio) |
| grok     | workspace Grok |
| codex    | workspace do repo (UI rica — outro produto) |

## Dia a dia

```bash
gpt              # default (agente no ~/projects)
gpt chat         # TUI conversa só (sem loop)
herdr agent list # chatgpt + grok + codex…
python3 ~/.config/gpt-cli/herdr_layout.py   # separa ChatGPT largo
```

Mesmas threads da conta Plus no site. Código pesado: painel Grok/Codex no Herdr.

Plugin: action **Sincronizar agentes Herdr** · atalho `prefix+g` (open ChatGPT)

## Grok Build (Composer)

Hooks em `~/.grok/hooks/herdr.json` (SessionStart/Stop) + bridge. Sidebar **grok** = TUI no painel Herdr (`herdr agent start`).

Manual sync:

```bash
python3 ~/.config/gpt-cli/herdr_ipc.py sync-all idle
python3 ~/.config/gpt-cli/herdr_grok_start.py   # só se grok sumiu da lista
```