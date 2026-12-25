#!/usr/bin/env python3
"""Bootstrap automático: Herdr plugin + sync CDP + painel ChatGPT."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CFG = Path(__file__).resolve().parent
CREDS = Path(
    os.environ.get("CHATGPT_CREDENTIALS", str(Path.home() / ".chatgpt" / "creds.json"))
).expanduser()
sys.path.insert(0, str(CFG))
from gpt_tokens import bundle_complete, bundle_fresh, load_creds  # noqa: E402
PLUGIN = CFG / "herdr-plugin-chatgpt-web"
BIN = Path.home() / "bin"
HERDR_CFG = Path.home() / ".config/herdr/config.toml"
KEY_MARKER = "dnorio.chatgpt-web.open"
HERDR_APP = CFG / "scripts/herdr-app.sh"


def _run(argv: list[str], *, quiet: bool) -> int:
    try:
        p = subprocess.run(
            argv,
            cwd=str(CFG),
            env={**os.environ, "PATH": f"{BIN}:{os.environ.get('PATH', '')}"},
            capture_output=quiet,
            text=True,
        )
        if not quiet and p.stdout:
            sys.stdout.write(p.stdout)
        if not quiet and p.stderr:
            sys.stderr.write(p.stderr)
        return p.returncode
    except FileNotFoundError:
        return 127


def _herdr_ok() -> bool:
    if not shutil.which("herdr"):
        return False
    return _run(["herdr", "status", "client"], quiet=True) == 0


def _herdr_json(argv: list[str]) -> dict | None:
    try:
        p = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": f"{BIN}:{os.environ.get('PATH', '')}"},
        )
    except FileNotFoundError:
        return None
    if p.returncode != 0 or not p.stdout.strip():
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def link_plugin(quiet: bool) -> None:
    if not PLUGIN.is_dir():
        return
    _run(
        ["herdr", "plugin", "link", str(PLUGIN)],
        quiet=quiet,
    )


def patch_herdr_config() -> None:
    if not HERDR_CFG.parent.is_dir():
        HERDR_CFG.parent.mkdir(parents=True, exist_ok=True)
    text = HERDR_CFG.read_text() if HERDR_CFG.is_file() else "onboarding = false\n"
    if KEY_MARKER in text:
        return
    block = """

# ChatGPT web (plugin local dnorio.chatgpt-web)
[[keys.command]]
key = "prefix+g"
type = "plugin_action"
command = "dnorio.chatgpt-web.open"
description = "ChatGPT TUI"
"""
    HERDR_CFG.write_text(text.rstrip() + "\n" + block)


def sync_auto(quiet: bool) -> int:
    py = CFG / "gpt-sync-cdp.py"
    data = load_creds(CREDS)
    if data and data.get("auth") and data.get("cookie") and bundle_fresh(data, max_age=300):
        return 0
    if data and data.get("auth") and data.get("cookie") and bundle_complete(data):
        return _run(
            [sys.executable, str(py), "--no-reload", "--wait", "18"],
            quiet=quiet,
        )
    return _run([sys.executable, str(py), "--auto"], quiet=quiet)


def _find_grok_anchor() -> tuple[str | None, str | None]:
    data = _herdr_json(["herdr", "pane", "list"])
    if not data:
        return None, None
    for pane in data.get("result", {}).get("panes", []):
        title = (pane.get("terminal_title") or "").lower()
        stripped = (pane.get("terminal_title_stripped") or "").lower()
        if title.rstrip().endswith("grok") or stripped.rstrip().endswith("grok"):
            return pane.get("pane_id"), pane.get("workspace_id")
        sess = pane.get("agent_session") or {}
        if sess.get("agent") == "grok":
            return pane.get("pane_id"), pane.get("workspace_id")
    return None, None


def _existing_chatgpt_pane(workspace_id: str | None) -> str | None:
    data = _herdr_json(["herdr", "pane", "list"])
    if not data:
        return None
    for pane in data.get("result", {}).get("panes", []):
        if workspace_id and pane.get("workspace_id") != workspace_id:
            continue
        if pane.get("label") == "ChatGPT":
            return pane.get("pane_id")
        if pane.get("display_agent") == "ChatGPT" and pane.get("title") == "ChatGPT Web":
            return pane.get("pane_id")
    return None


def _close_orphan_chatgpt_workspace(*, grok_ws: str | None, quiet: bool) -> None:
    """Fecha workspace extra só com ChatGPT (ex.: w3 órfão)."""
    data = _herdr_json(["herdr", "workspace", "list"])
    if not data:
        return
    panes_data = _herdr_json(["herdr", "pane", "list"])
    by_ws: dict[str, list[dict]] = {}
    if panes_data:
        for p in panes_data.get("result", {}).get("panes", []):
            by_ws.setdefault(p.get("workspace_id", ""), []).append(p)
    for ws in data.get("result", {}).get("workspaces", []):
        wid = ws.get("workspace_id") or ws.get("id")
        if grok_ws and wid == grok_ws:
            continue
        plist = by_ws.get(wid, [])
        if len(plist) != 1:
            continue
        p = plist[0]
        if p.get("display_agent") == "ChatGPT" or p.get("title") == "ChatGPT Web":
            _run(["herdr", "workspace", "close", str(wid)], quiet=quiet)


def open_herdr_pane(quiet: bool, *, force: bool = False) -> None:
    """ChatGPT em workspace próprio (não split no meio do Grok)."""
    if not _herdr_ok():
        return
    layout = CFG / "herdr_layout.py"
    if layout.is_file():
        _run([sys.executable, str(layout)], quiet=quiet)
        return

    # fallback legado
    _run(
        [
            "herdr",
            "plugin",
            "pane",
            "open",
            "--plugin",
            "dnorio.chatgpt-web",
            "--entrypoint",
            "app",
        ],
        quiet=quiet,
    )


def sync_grok_herdr(quiet: bool) -> None:
    bridge = Path.home() / ".grok/hooks/herdr-build-bridge.py"
    if bridge.is_file():
        _run([sys.executable, str(bridge), "sync"], quiet=quiet)


def report_pane_agent() -> None:
    if os.environ.get("HERDR_ENV") != "1":
        return
    pane = os.environ.get("HERDR_PANE_ID")
    sock = os.environ.get("HERDR_SOCKET_PATH")
    if not pane or not sock or not shutil.which("herdr"):
        return
    _run(
        [
            "herdr",
            "pane",
            "report-metadata",
            pane,
            "--source",
            "dnorio.chatgpt-web",
            "--display-agent",
            "ChatGPT",
            "--title",
            "ChatGPT Web",
        ],
        quiet=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--no-pane", action="store_true")
    parser.add_argument(
        "--open-pane",
        action="store_true",
        help="Só abre/foca painel ChatGPT no Herdr (split ao lado do agent)",
    )
    args = parser.parse_args()

    if args.open_pane:
        open_herdr_pane(args.quiet, force=True)
        return 0

    link_plugin(args.quiet)
    patch_herdr_config()
    sync_code = sync_auto(args.quiet)
    if not args.no_pane:
        open_herdr_pane(args.quiet, force=True)
    sync_grok_herdr(args.quiet)
    report_pane_agent()
    _run(
        [sys.executable, str(CFG / "herdr_watchdog.py"), "start"],
        quiet=True,
    )
    _run(
        [sys.executable, str(CFG / "herdr_ipc.py"), "sync-all", "idle"],
        quiet=True,
    )
    _run([sys.executable, str(CFG / "herdr_grok_start.py")], quiet=True)

    if not args.quiet:
        if sync_code == 0:
            print("Bootstrap OK — roda: gpt")
        else:
            print("Bootstrap: sync falhou (Chrome CDP :9222 + chatgpt.com logado?)")
    return 0 if sync_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())