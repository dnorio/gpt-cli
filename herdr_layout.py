#!/usr/bin/env python3
"""Separa ChatGPT e Grok — um workspace cada, sem 3 painéis amontoados."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CFG = Path(__file__).resolve().parent
CHATGPT_LABEL = "ChatGPT"
GROK_LABEL = "Grok"
PROJECTS = Path.home() / "projects"


def _json(argv: list[str], *, timeout: float = 30) -> dict | None:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    if not (p.stdout or "").strip():
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def _panes() -> list[dict]:
    data = _json(["herdr", "pane", "list"])
    return (data or {}).get("result", {}).get("panes", [])


def _agents() -> dict[str, str]:
    data = _json(["herdr", "agent", "list"])
    out: dict[str, str] = {}
    for a in (data or {}).get("result", {}).get("agents", []):
        out[a.get("agent", "")] = a.get("pane_id", "")
    return out


def _workspace_labels() -> dict[str, str]:
    data = _json(["herdr", "workspace", "list"])
    out: dict[str, str] = {}
    for w in (data or {}).get("result", {}).get("workspaces", []):
        wid = w.get("workspace_id", "")
        out[wid] = (w.get("label") or "").strip()
    return out


def _rename_workspace(wid: str, label: str) -> None:
    subprocess.run(
        ["herdr", "workspace", "rename", wid, label],
        capture_output=True,
        timeout=10,
    )


def _close_pane(pane_id: str) -> None:
    subprocess.run(
        ["herdr", "pane", "close", pane_id],
        capture_output=True,
        timeout=10,
    )


def _move_chatgpt_own_workspace(pane_id: str) -> None:
    subprocess.run(
        [
            "herdr",
            "pane",
            "move",
            pane_id,
            "--new-workspace",
            "--label",
            CHATGPT_LABEL,
            "--no-focus",
        ],
        capture_output=True,
        timeout=15,
    )


def _open_chatgpt_workspace() -> str | None:
    data = _json(
        [
            "herdr",
            "workspace",
            "create",
            "--label",
            CHATGPT_LABEL,
            "--cwd",
            str(PROJECTS),
            "--no-focus",
        ]
    )
    if not data:
        return None
    return (data.get("result") or {}).get("root_pane", {}).get("pane_id")


def _start_chatgpt_in_pane(pane_id: str) -> None:
    wid = pane_id.split(":")[0]
    subprocess.run(
        [
            "herdr",
            "plugin",
            "pane",
            "open",
            "--plugin",
            "dnorio.chatgpt-web",
            "--entrypoint",
            "app",
            "--placement",
            "zoomed",
            "--workspace",
            wid,
            "--cwd",
            str(PROJECTS),
            "--no-focus",
        ],
        capture_output=True,
        timeout=30,
    )


def _dedupe_chatgpt_workspaces() -> None:
    """Fecha painéis ChatGPT vazios duplicados (mesmo título, sem agente)."""
    panes = _panes()
    agents = _agents()
    agent_panes = set(agents.values())
    chatgpt_panes = [
        p
        for p in panes
        if (p.get("title") or "").startswith("ChatGPT")
        or p.get("display_agent") == "ChatGPT"
        or p.get("label") == "ChatGPT"
    ]
    keep = agents.get("chatgpt")
    labels = _workspace_labels()
    chat_ws_ids = {w for w, lb in labels.items() if lb == CHATGPT_LABEL}
    for p in sorted(chatgpt_panes, key=lambda x: x.get("pane_id", "")):
        pid = p.get("pane_id")
        if not pid or pid == keep or pid in agent_panes:
            continue
        if p.get("agent") in ("chatgpt", "grok", "codex"):
            continue
        _close_pane(pid)
    # Shell zumbi no workspace ChatGPT (split extra sem agente)
    for p in panes:
        pid = p.get("pane_id")
        if not pid or pid == keep or pid in agent_panes:
            continue
        if p.get("workspace_id") not in chat_ws_ids:
            continue
        if p.get("agent") in ("chatgpt", "grok", "codex"):
            continue
        title = (p.get("title") or "") + (p.get("terminal_title") or "")
        if p.get("agent") is None and "ChatGPT" not in title:
            _close_pane(pid)


def separate(*, focus_chatgpt: bool = False) -> None:
    agents = _agents()
    panes = _panes()
    labels = _workspace_labels()
    agent_panes = set(agents.values())

    chat_pane = agents.get("chatgpt")
    grok_pane = agents.get("grok")

    # Workspace dedicado ChatGPT (rótulo ChatGPT)
    chat_ws = next((w for w, lb in labels.items() if lb == CHATGPT_LABEL), None)

    if chat_pane:
        p = next((x for x in panes if x.get("pane_id") == chat_pane), None)
        ws = (p or {}).get("workspace_id")
        grok_ws = None
        if grok_pane:
            gp = next((x for x in panes if x.get("pane_id") == grok_pane), None)
            grok_ws = (gp or {}).get("workspace_id")
        if ws and grok_ws and ws == grok_ws:
            _move_chatgpt_own_workspace(chat_pane)
            panes = _panes()
            labels = _workspace_labels()
            chat_ws = next(
                (w for w, lb in labels.items() if lb == CHATGPT_LABEL), chat_ws
            )

    if not chat_pane and not chat_ws:
        root = _open_chatgpt_workspace()
        if root:
            _start_chatgpt_in_pane(root)

    # Grok: só um painel agente no workspace Grok/projects
    if grok_pane:
        gp = next((x for x in panes if x.get("pane_id") == grok_pane), None)
        gws = (gp or {}).get("workspace_id")
        if gws:
            lb = labels.get(gws, "")
            if lb not in (GROK_LABEL, "projects", "Grok"):
                _rename_workspace(gws, GROK_LABEL)
            elif lb == "projects":
                _rename_workspace(gws, GROK_LABEL)

    # Fecha lixo: mesmo workspace que grok/chatgpt mas sem agente na lista
    panes = _panes()
    agents = _agents()
    agent_panes = set(agents.values())
    by_ws: dict[str, list[dict]] = {}
    for p in panes:
        by_ws.setdefault(p.get("workspace_id", ""), []).append(p)

    for wid, plist in by_ws.items():
        if len(plist) < 2:
            continue
        lb = labels.get(wid, "")
        if lb not in (GROK_LABEL, "projects", CHATGPT_LABEL) and wid not in (
            chat_ws,
        ):
            continue
        for p in plist:
            pid = p.get("pane_id")
            if not pid or pid in agent_panes:
                continue
            if p.get("agent") in ("chatgpt", "grok", "codex"):
                continue
            title = (p.get("title") or "") + (p.get("display_agent") or "")
            if pid in agent_panes:
                continue
            # shell zumbi (ex. antigo Grok Build sem agent)
            if "Grok Build" in title or p.get("display_agent") == "Grok Build":
                _close_pane(pid)
            elif lb == GROK_LABEL and len(plist) > 1 and p.get("agent_status") == "unknown":
                if agents.get("grok") and pid != agents["grok"]:
                    _close_pane(pid)

    _dedupe_chatgpt_workspaces()
    agents = _agents()
    chat_pane = agents.get("chatgpt") or chat_pane
    if focus_chatgpt and chat_pane:
        subprocess.run(
            ["herdr", "agent", "focus", "chatgpt"],
            capture_output=True,
            timeout=8,
        )
        subprocess.run(
            ["herdr", "pane", "zoom", chat_pane, "on"],
            capture_output=True,
            timeout=8,
        )

    # Lixo de teste
    for wid, lb in labels.items():
        if lb.startswith("_test"):
            subprocess.run(
                ["herdr", "workspace", "close", wid],
                capture_output=True,
                timeout=10,
            )


def main() -> int:
    quiet = "--quiet" in sys.argv
    focus = "--focus" in sys.argv or not quiet
    if subprocess.run(["herdr", "status", "client"], capture_output=True).returncode:
        print("Herdr offline", file=sys.stderr)
        return 1
    separate(focus_chatgpt=focus)
    subprocess.run(
        [sys.executable, str(CFG / "herdr_ipc.py"), "sync-all", "idle"],
        capture_output=True,
        timeout=20,
    )
    labels = _workspace_labels()
    agents = _agents()
    if not quiet:
        for name, pid in sorted(agents.items()):
            p = next((x for x in _panes() if x.get("pane_id") == pid), {})
            ws = p.get("workspace_id", "?")
            print(f"{name}: {pid} · workspace {ws} ({labels.get(ws, '?')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())