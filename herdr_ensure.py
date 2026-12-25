#!/usr/bin/env python3
"""Checklist: ChatGPT + Grok + watchdog no Herdr."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CFG = Path(__file__).resolve().parent


def _run(cmd: list[str], *, quiet: bool = True) -> int:
    return subprocess.run(
        cmd,
        cwd=str(CFG),
        capture_output=quiet,
        text=True,
        timeout=180,
    ).returncode


def _agents() -> dict[str, str]:
    p = subprocess.run(
        ["herdr", "agent", "list"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    out: dict[str, str] = {}
    try:
        for a in json.loads(p.stdout)["result"]["agents"]:
            out[a["agent"]] = a.get("pane_id", "?")
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    return out


def main() -> int:
    if _run(["herdr", "status", "client"]) != 0:
        print("FAIL: Herdr client offline")
        return 1

    _run(["herdr", "plugin", "link", str(CFG / "herdr-plugin-chatgpt-web")])
    _run([sys.executable, str(CFG / "herdr_layout.py")])
    _run([sys.executable, str(CFG / "gpt-autobootstrap.py"), "--open-pane"], quiet=True)
    _run([sys.executable, str(CFG / "herdr_grok_start.py")])
    _run([sys.executable, str(CFG / "herdr_ipc.py"), "sync-all", "idle"])
    _run([sys.executable, str(CFG / "herdr_watchdog.py"), "start"])

    agents = _agents()
    ok = True
    for name in ("chatgpt", "grok"):
        if name in agents:
            print(f"OK: {name} @ {agents[name]}")
        else:
            print(f"FAIL: {name} não está em herdr agent list")
            ok = False

    if ok:
        print("OK: integração Herdr (chatgpt + grok)")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())