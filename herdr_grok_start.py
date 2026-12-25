#!/usr/bin/env python3
"""Grok no `herdr agent list` — split + `herdr agent start --kind grok`."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))
from herdr_ipc import grok_build_session_id  # noqa: E402

AGENT_NAME = "grok"
PROJECTS = Path.home() / "projects"


def _herdr_json(argv: list[str], *, timeout: float = 30) -> dict | None:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    raw = (p.stdout or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if data.get("error"):
        return data
    if p.returncode != 0 and not data.get("result"):
        return None
    return data


def _grok_in_list() -> str | None:
    data = _herdr_json(["herdr", "agent", "list"])
    if not data:
        return None
    for a in data.get("result", {}).get("agents", []):
        if a.get("agent") == AGENT_NAME:
            return a.get("pane_id")
    return None


def _chatgpt_anchor_pane() -> str | None:
    data = _herdr_json(["herdr", "pane", "list"])
    if not data:
        return None
    for p in data.get("result", {}).get("panes", []):
        if p.get("agent") == "chatgpt" or p.get("label") == "ChatGPT":
            return p.get("pane_id")
    return None


def _workspace_root_pane(ws: str = "w1") -> str | None:
    data = _herdr_json(["herdr", "pane", "list", "--workspace", ws])
    if not data:
        return None
    panes = data.get("result", {}).get("panes", [])
    if not panes:
        return None
    return panes[0].get("pane_id")


def _grok_workspace_anchor() -> str | None:
    """Prefer painel grok existente ou raiz do workspace Grok/projects (sem split embaixo do ChatGPT)."""
    existing = _grok_in_list()
    if existing:
        return existing
    data = _herdr_json(["herdr", "pane", "list"])
    if not data:
        return None
    labels = {}
    wdata = _herdr_json(["herdr", "workspace", "list"])
    if wdata:
        for w in wdata.get("result", {}).get("workspaces", []):
            labels[w.get("workspace_id", "")] = (w.get("label") or "").lower()
    for p in data.get("result", {}).get("panes", []):
        if p.get("agent") == "grok":
            return p.get("pane_id")
    for p in data.get("result", {}).get("panes", []):
        ws = p.get("workspace_id", "")
        if labels.get(ws) in ("grok", "projects") and p.get("agent") != "chatgpt":
            if p.get("pane_id"):
                return p.get("pane_id")
    return _chatgpt_anchor_pane()


def _split_shell_pane(anchor: str) -> str | None:
    data = _herdr_json(
        [
            "herdr",
            "pane",
            "split",
            anchor,
            "--direction",
            "right",
            "--cwd",
            str(PROJECTS),
            "--no-focus",
        ]
    )
    if not data or data.get("error"):
        return None
    return (data.get("result") or {}).get("pane", {}).get("pane_id")


def _try_start(pane_id: str, sid: str | None, timeout_ms: int) -> bool:
    argv = [
        "herdr",
        "agent",
        "start",
        AGENT_NAME,
        "--kind",
        "grok",
        "--pane",
        pane_id,
        "--timeout",
        str(timeout_ms),
    ]
    if sid:
        argv.extend(["--", "grok", "--resume", sid])
    else:
        argv.extend(["--", "grok"])
    try:
        p = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=(timeout_ms / 1000) + 45,
        )
    except subprocess.TimeoutExpired:
        return _grok_in_list() is not None
    if p.returncode == 0:
        return True
    err = (p.stdout or "") + (p.stderr or "")
    return "agent_started" in err or _grok_in_list() is not None


def start_grok(*, resume: bool = True, timeout_ms: int = 120_000) -> bool:
    existing = _grok_in_list()
    if existing:
        return True

    sid = grok_build_session_id() if resume else None
    anchor = _grok_workspace_anchor() or _workspace_root_pane("w1")
    if not anchor:
        ws = _herdr_json(["herdr", "workspace", "create", "--cwd", str(PROJECTS)])
        anchor = (ws.get("result") or {}).get("pane", {}).get("pane_id") if ws else None
    if not anchor:
        return False

    pane = anchor
    if not _try_start(pane, sid, timeout_ms):
        pane = _split_shell_pane(anchor) or anchor
        if pane != anchor and not _try_start(pane, sid, timeout_ms):
            pane = anchor

    if not pane:
        return False

    subprocess.run(
        ["herdr", "pane", "rename", pane, "Grok"],
        capture_output=True,
        timeout=5,
    )
    subprocess.run(
        [
            "herdr",
            "pane",
            "report-metadata",
            pane,
            "--source",
            "herdr:grok",
            "--display-agent",
            "Grok",
            "--title",
            "Grok Build",
        ],
        capture_output=True,
        timeout=8,
    )

    if _try_start(pane, sid, timeout_ms):
        return True
    time.sleep(1)
    return _grok_in_list() is not None


def main() -> int:
    return 0 if start_grok() else 1


if __name__ == "__main__":
    raise SystemExit(main())