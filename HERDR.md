# Herdr + ChatGPT + Grok

## Bootstrap (recommended)

```bash
gpt herdr
# or
gpt-herdr
```

Does: plugin link · ChatGPT split (w1) · `herdr agent start` Grok · sync · watchdog · checks `herdr agent list`.

Expected:

| Agent   | Typical pane |
|---------|----------------|
| chatgpt | **ChatGPT** workspace (full width — narrow splits break gpty layout) |
| grok    | Grok workspace |
| codex   | repo workspace (rich UI — different product) |

## Daily use

```bash
gpt              # default (agent in ~/projects)
gpt chat         # chat TUI only (no agent loop)
herdr agent list # chatgpt + grok + codex…
python3 ~/.config/gpt-cli/herdr_layout.py   # widen ChatGPT pane
```

Same threads as your Plus account on the site. Heavy coding: Grok/Codex panes in Herdr.

Plugin: **Sync Herdr agents** action · shortcut `prefix+g` (open ChatGPT)

## Grok Build (Composer)

Hooks in `~/.grok/hooks/herdr.json` (SessionStart/Stop) + bridge. Sidebar **grok** = TUI in the Herdr pane (`herdr agent start`).

Manual sync:

```bash
python3 ~/.config/gpt-cli/herdr_ipc.py sync-all idle
python3 ~/.config/gpt-cli/herdr_grok_start.py   # only if grok vanished from the list
```