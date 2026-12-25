# Shortcuts

## Composer
| Key | Action |
|-----|--------|
| Enter / Ctrl+S / Ctrl+J | Send |
| Ctrl+N | New conversation |
| Ctrl+R / Ctrl+H | Thread history |
| Ctrl+T | Model + thinking |
| Ctrl+O | Attach file |
| Ctrl+V | Paste text or image (xclip) |
| **F8** / Ctrl+Shift+V | Windows screenshot → attach (`gs` / `latest.png`) |
| Ctrl+U | Clear draft |
| Alt+U | Undo clear |
| F3 / Tab | Sidebar (attachments) |
| PageUp / Down | Scroll transcript |
| **Ctrl+C** (draft focused) | Cancel stuck send |
| **F9** / Ctrl+\\ | Kill TUI (cancel + exit) |
| Ctrl+Shift+C | Cancel send |
| Ctrl+Q | Quit (once cancels if WAITING) |
| **?** | This panel |

## Transcript
| Action | How |
|--------|-----|
| Focus message | Click bubble |
| Navigate | ↑ ↓ or Tab |
| Copy | **c** or double-click |
| Select | Drag |
| Quote in composer | Enter on focused msg |
| Expand block | Space |

## History
↑↓ · **Enter** resumes (`gpt` agent) or opens (`gpt chat`) · **o** read-only · **r** on saved view continues thread in chat.

## / commands
`/new` `/resume ID` `/model` `/images` `/quit` `/help`

## Local files (`GPT_WORKSPACE`, default `~/projects`)
| Use | What it does |
|-----|----------------|
| `@path` | Embeds file or listing before send |
| `/cat PATH` | Pastes content into composer |
| `/ls [PATH]` | Listing in composer |
| `/run command` | Shell output in composer |
| `/pwd` `/ws` | cwd + workspace |
| `/local` | Help |

## Herdr
Wide window: `gpt layout`

## Screenshot (WSL)
1. Win+Shift+S on Windows  
2. F8 in the TUI