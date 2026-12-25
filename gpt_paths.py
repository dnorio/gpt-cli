"""Canonical paths — credentials on user disk only, never in the repo."""
from __future__ import annotations

import os
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent


def package_root() -> Path:
    """Installed code root (repo checkout or ~/.config/gpt-cli)."""
    raw = os.environ.get("GPT_CLI_CFG", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return _PKG_ROOT


def credentials_path() -> Path:
    return Path(
        os.environ.get(
            "CHATGPT_CREDENTIALS",
            str(Path.home() / ".chatgpt" / "creds.json"),
        )
    ).expanduser()


def gpty_python_default() -> Path:
    return Path(
        os.environ.get(
            "GPT_PYTHON",
            str(Path.home() / ".local/share/uv/tools/gpty/bin/python"),
        )
    ).expanduser()


def workspace_path() -> Path:
    return Path(os.environ.get("GPT_WORKSPACE", str(Path.home() / "projects"))).expanduser().resolve()


def system_prompt_path() -> Path:
    return package_root() / "harness" / "SYSTEM.md"


def env_script_path() -> Path:
    return package_root() / "env.sh"


def zero_conversation_id() -> str | None:
    raw = os.environ.get("GPT_ZERO_CONV_ID", "").strip()
    return raw or None