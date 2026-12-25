#!/usr/bin/env python3
"""Shared launcher helpers: gpt chat + harness TUIs."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from gpt_paths import (
    credentials_path,
    package_root,
    system_prompt_path,
    workspace_path,
    zero_conversation_id,
)

CFG = package_root()
ENV_SH = CFG / "env.sh"
CREDS = credentials_path()
BIN = Path.home() / "bin"
SCRATCH_FILE = CFG / "scratch-conversation-id"
SYSTEM_PROMPT = system_prompt_path()


def env_dict() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{BIN}:{env.get('PATH', '')}"
    env.pop("NO_COLOR", None)
    env.setdefault("TERM", "xterm-256color")
    env.setdefault("COLORTERM", "truecolor")
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        env.pop(k, None)
    try:
        from herdr_ipc import ensure_herdr_env

        env = ensure_herdr_env(env)
    except Exception:
        pass
    if ENV_SH.is_file():
        out = subprocess.run(
            ["bash", "-c", f"source '{ENV_SH}' && env -0"],
            capture_output=True,
            check=False,
        )
        if out.returncode == 0:
            for chunk in out.stdout.split(b"\0"):
                if b"=" in chunk:
                    key, _, val = chunk.partition(b"=")
                    try:
                        env[key.decode()] = val.decode()
                    except UnicodeDecodeError:
                        pass
    return env


def gpty_python(env: dict[str, str]) -> str:
    py = env.get("GPT_PYTHON", str(Path.home() / ".local/share/uv/tools/gpty/bin/python"))
    if not Path(py).is_file():
        py = shutil.which("python3") or "python3"  # type: ignore[name-defined]
    return py


def herdr_watchdog_async() -> None:
    w = CFG / "herdr_watchdog.py"
    if w.is_file():
        subprocess.Popen(
            [sys.executable, str(w), "start"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def bootstrap_async(env: dict[str, str]) -> None:
    if os.environ.get("GPT_SKIP_BOOT") == "1":
        return
    boot = CFG / "gpt-autobootstrap.py"
    if not boot.is_file():
        return
    subprocess.Popen(
        [sys.executable, str(boot), "--quiet", "--no-pane"],
        cwd=str(CFG),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def pin_herdr_pane(env: dict[str, str]) -> dict[str, str]:
    try:
        from herdr_ipc import active_pane_id, ensure_herdr_env, pin_active_pane, resolve_pane_id

        env = ensure_herdr_env(env)
        pid = active_pane_id() or resolve_pane_id()
        if pid:
            pin_active_pane(pid)
            env["HERDR_PANE_ID"] = pid
            env["HERDR_ENV"] = "1"
    except Exception:
        pass
    return env


def layout_if_narrow() -> None:
    cols = term_cols()
    if cols and cols < 100 and os.environ.get("GPT_SKIP_LAYOUT") != "1":
        subprocess.Popen(
            [sys.executable, str(CFG / "herdr_layout.py"), "--quiet"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def term_cols() -> int:
    try:
        return shutil.get_terminal_size().columns
    except OSError:
        return 0


def token_args(creds: Path = CREDS) -> list[str]:
    from gpt_tokens import bundle_fresh, load_creds, token_argv, write_sidecar

    if bundle_fresh(load_creds(creds)):
        write_sidecar(creds)
        return token_argv(creds)
    return []


def conversation_id() -> str | None:
    mode = os.environ.get("GPT_THREAD", "").strip().lower()
    if mode in ("zero", "pz", "project-zero"):
        return zero_conversation_id()
    env_conv = os.environ.get("GPT_CONV_ID", "").strip()
    if env_conv:
        return env_conv
    if os.environ.get("GPT_CONTINUE", "").strip() in ("1", "yes", "true"):
        try:
            return SCRATCH_FILE.read_text().strip() or None
        except OSError:
            return None
    return None


def workspace_dir(env: dict[str, str]) -> Path:
    raw = env.get("GPT_WORKSPACE", "")
    if raw:
        return Path(raw).expanduser().resolve()
    return workspace_path()


def herdr_register_verbose() -> None:
    """Register chatgpt agent; warn when Herdr pane is wrong."""
    try:
        from herdr_ipc import herdr_client_up, herdr_env_status, register_chatgpt

        if not herdr_client_up():
            return
        st = herdr_env_status()
        if not register_chatgpt(state="idle"):
            if not os.environ.get("HERDR_PANE_ID"):
                sys.stderr.write(
                    "Herdr: missing HERDR_PANE_ID — open ChatGPT pane in Herdr, then run `gpt`. "
                    "See: gpt env · gpt restart\n"
                )
            elif st.get("pane_env_match") == "stale":
                sys.stderr.write(
                    f"Herdr: HERDR_PANE_ID={st.get('HERDR_PANE_ID')} ≠ focus {st.get('herdr_pane_current')} "
                    "— run `gpt` in the correct pane.\n"
                )
    except Exception:
        pass


def prelaunch(*, herdr_hints: bool = False) -> None:
    """Herdr watchdog + registration + background CDP sync (non-blocking)."""
    from gpt_integrations import herdr_register_idle, sync_creds_background_if_needed

    herdr_watchdog_async()
    try:
        if herdr_hints:
            herdr_register_verbose()
        else:
            herdr_register_idle()
    except Exception:
        pass
    sync_creds_background_if_needed()