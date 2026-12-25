#!/usr/bin/env python3
"""Default `gpt`: gpty agent loop on the local workspace."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))

from gpt_launch import (  # noqa: E402
    CREDS,
    SYSTEM_PROMPT,
    bootstrap_async,
    env_dict,
    gpty_python,
    layout_if_narrow,
    pin_herdr_pane,
    prelaunch,
    term_cols,
    token_args,
    workspace_dir,
)


def build_harness_argv(
    env: dict[str, str],
    *,
    cfg: Path | None = None,
    creds: Path | None = None,
    tokens: list[str] | None = None,
) -> list[str]:
    """Argv para gpty harness — flags globais ANTES do subcomando harness."""
    cfg = cfg or _CFG
    creds = creds or CREDS
    tokens = tokens if tokens is not None else token_args()

    root = workspace_dir(env)
    py = gpty_python(env)
    entry = str(cfg / "gpty_harness_entry.py")
    system = SYSTEM_PROMPT if SYSTEM_PROMPT.is_file() else None
    model = os.environ.get("GPT_MODEL", "").strip()
    thinking = os.environ.get("GPT_THINKING", "").strip()

    argv = [
        py,
        entry,
        "--credentials",
        str(creds),
        "--image-style",
        os.environ.get("GPT_IMAGE_STYLE", "auto"),
        *tokens,
    ]
    if model:
        argv.extend(["--model", model])
    if thinking:
        argv.extend(["--thinking", thinking])
    argv.extend(["harness", "--workspace", str(root)])
    if system:
        argv.extend(["--system", str(system)])
    return argv


def main() -> int:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print("Precisa de TTY.", file=sys.stderr)
        return 2

    prelaunch()
    layout_if_narrow()

    env = pin_herdr_pane(env_dict())
    if os.environ.get("GPT_SKIP_BOOT") != "1":
        bootstrap_async(env)

    cols = term_cols()
    if cols and cols < 100:
        sys.stderr.write(f"Terminal estreito ({cols} col). Rode `gpt layout`.\n")
    sys.stderr.write("Abrindo ChatGPT…\n")
    sys.stderr.flush()

    root = workspace_dir(env)
    try:
        os.chdir(root)
    except OSError:
        pass

    argv = build_harness_argv(env)
    os.execvpe(argv[0], argv, env)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())