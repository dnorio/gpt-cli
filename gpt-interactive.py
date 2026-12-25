#!/usr/bin/env python3
"""ChatGPT web — gpty TUI (Textual). `gpt chat` and Herdr pane."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))

from gpt_launch import (  # noqa: E402
    CREDS,
    bootstrap_async,
    conversation_id,
    env_dict,
    gpty_python,
    layout_if_narrow,
    pin_herdr_pane,
    prelaunch,
    term_cols,
    token_args,
)


def main() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("gpt requires a TTY. Use: gpt-go 'msg' or GPT_PLAIN=1 gpt", file=sys.stderr)
        return 2

    prelaunch(herdr_hints=True)
    layout_if_narrow()

    env = pin_herdr_pane(env_dict())
    if os.environ.get("GPT_SKIP_BOOT") != "1":
        bootstrap_async(env)

    cols = term_cols()
    if cols and cols < 100:
        sys.stderr.write(f"Terminal estreito ({cols} col). `gpt layout` deixa a janela larga.\n")
    sys.stderr.write("Abrindo chat…\n")
    sys.stderr.flush()

    py = gpty_python(env)
    tok = token_args(CREDS)
    entry = str(_CFG / "gpty_entry.py")
    argv = [
        py,
        entry,
        "--credentials",
        str(CREDS),
        "--image-style",
        os.environ.get("GPT_IMAGE_STYLE", "auto"),
        *tok,
    ]
    model = os.environ.get("GPT_MODEL", "").strip()
    if model:
        argv.extend(["--model", model])

    conv = conversation_id()
    if conv:
        argv.extend(["resume", conv])
    else:
        argv.append("tui")

    os.execvpe(py, argv, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())