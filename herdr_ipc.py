#!/usr/bin/env python3
"""Herdr pane API via UNIX socket (funciona fora do pane se o painel já tem sessão)."""
from __future__ import annotations

import json
import os
import random
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

SOURCE_CHATGPT = "dnorio.chatgpt-web"
AGENT_CHATGPT = "chatgpt"

SEQ_FILE = Path.home() / ".config/gpt-cli/.herdr-report-seq"
ACTIVE_PANE_FILE = Path.home() / ".config/gpt-cli/.herdr-active-pane"

_STATE_LOCK = threading.Lock()
_last_state: tuple[str, float] = ("", 0.0)


def _socket_path() -> str | None:
    env = os.environ.get("HERDR_SOCKET_PATH")
    if env:
        return env
    p = Path.home() / ".config/herdr/herdr.sock"
    return str(p) if p.is_socket() else None


def _next_seq() -> int:
    try:
        n = int(SEQ_FILE.read_text().strip())
    except (OSError, ValueError):
        n = int(time.time() * 1000)
    n += 1
    try:
        SEQ_FILE.parent.mkdir(parents=True, exist_ok=True)
        SEQ_FILE.write_text(str(n))
    except OSError:
        pass
    return n


def request(method: str, params: dict) -> dict | None:
    sock_path = _socket_path()
    if not sock_path:
        return None
    req_id = f"herdr-ipc:{time.time_ns()}:{random.randrange(1_000_000):06d}"
    body = {
        "id": req_id,
        "method": method,
        "params": {**params, "seq": params.get("seq", _next_seq())},
    }
    try:
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(1.0)
        client.connect(sock_path)
        client.sendall((json.dumps(body) + "\n").encode())
        chunks: list[bytes] = []
        while True:
            part = client.recv(65536)
            if not part:
                break
            chunks.append(part)
            if b"\n" in part:
                break
        client.close()
        raw = b"".join(chunks).decode(errors="replace")
        if not raw.strip():
            return None
        return json.loads(raw.split("\n", 1)[0])
    except (OSError, json.JSONDecodeError):
        return None


def report_session(
    pane_id: str,
    *,
    source: str,
    agent: str,
    session_id: str,
    resume_argv: list[str] | None = None,
) -> bool:
    params: dict = {
        "pane_id": pane_id,
        "source": source,
        "agent": agent,
        "agent_session_id": session_id,
    }
    if resume_argv:
        params["resume_argv"] = resume_argv
    r = request("pane.report_agent_session", params)
    return bool(r and not r.get("error"))


def report_state(
    pane_id: str,
    *,
    source: str,
    agent: str,
    state: str,
    session_id: str | None = None,
    message: str | None = None,
) -> bool:
    params: dict = {
        "pane_id": pane_id,
        "source": source,
        "agent": agent,
        "state": state,
    }
    if session_id:
        params["agent_session_id"] = session_id
    if message:
        params["message"] = message
    r = request("pane.report_agent", params)
    return bool(r and not r.get("error"))


def pin_active_pane(pane_id: str) -> None:
    try:
        ACTIVE_PANE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ACTIVE_PANE_FILE.write_text(pane_id.strip() + "\n")
        ACTIVE_PANE_FILE.chmod(0o600)
    except OSError:
        pass


def active_pane_id() -> str | None:
    pid = os.environ.get("HERDR_PANE_ID", "").strip()
    if pid:
        return pid
    try:
        v = ACTIVE_PANE_FILE.read_text().strip()
        return v or None
    except OSError:
        return None


def set_chatgpt_state(state: str, *, message: str | None = None) -> bool:
    """Estado Herdr (working/idle) no painel do processo — socket + CLI."""
    global _last_state
    now = time.monotonic()
    with _STATE_LOCK:
        if state == _last_state[0] and now - _last_state[1] < 1.2:
            return True
        _last_state = (state, now)

    pid = active_pane_id()
    if not pid or not herdr_client_up():
        return False
    sid = chatgpt_session_id()
    ok = report_state(
        pid,
        source=SOURCE_CHATGPT,
        agent=AGENT_CHATGPT,
        state=state,
        session_id=sid,
        message=message,
    )
    busy = Path.home() / ".config/gpt-cli/.herdr-chatgpt-busy"
    if state == "working":
        try:
            busy.touch()
        except OSError:
            pass
    elif state == "idle":
        busy.unlink(missing_ok=True)
    return ok


def _herdr_bin() -> str | None:
    return os.environ.get("HERDR_BIN_PATH") or shutil.which("herdr")


def herdr_client_up() -> bool:
    herdr = _herdr_bin()
    if not herdr:
        return False
    try:
        return (
            subprocess.run(
                [herdr, "status", "client"],
                capture_output=True,
                timeout=6,
            ).returncode
            == 0
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def current_pane_id() -> str | None:
    herdr = _herdr_bin()
    if not herdr:
        return None
    try:
        p = subprocess.run(
            [herdr, "pane", "current"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if p.returncode != 0:
            return None
        pane = json.loads(p.stdout).get("result", {}).get("pane") or {}
        pid = pane.get("pane_id")
        return pid if isinstance(pid, str) and pid else None
    except (json.JSONDecodeError, subprocess.TimeoutExpired, FileNotFoundError):
        return None


def herdr_env_status() -> dict[str, str]:
    cur = current_pane_id() or ""
    env_pane = os.environ.get("HERDR_PANE_ID", "").strip()
    sock = os.environ.get("HERDR_SOCKET_PATH", "").strip() or (_socket_path() or "")
    match = "n/a"
    if env_pane and cur:
        match = "ok" if env_pane == cur else "stale"
    reg = "unknown"
    if env_pane:
        info = _pane_info(env_pane) or {}
        reg = str(info.get("agent") or "none")
    return {
        "herdr_client": "up" if herdr_client_up() else "down",
        "HERDR_ENV": os.environ.get("HERDR_ENV", ""),
        "HERDR_PANE_ID": env_pane,
        "herdr_pane_current": cur,
        "pane_env_match": match,
        "pane_agent": reg,
        "HERDR_SOCKET_PATH": sock,
        "HERDR_WORKSPACE_ID": os.environ.get("HERDR_WORKSPACE_ID", ""),
        "HERDR_TAB_ID": os.environ.get("HERDR_TAB_ID", ""),
    }


def ensure_herdr_env(env: dict[str, str]) -> dict[str, str]:
    out = dict(env)
    if not herdr_client_up():
        return out
    sock = _socket_path()
    if sock:
        out.setdefault("HERDR_SOCKET_PATH", sock)
    herdr = _herdr_bin()
    if herdr:
        out.setdefault("HERDR_BIN_PATH", herdr)
    if out.get("HERDR_PANE_ID"):
        out.setdefault("HERDR_ENV", "1")
    return out


def resolve_pane_id(prefer: str | None = None) -> str | None:
    if prefer:
        return prefer
    env_id = os.environ.get("HERDR_PANE_ID", "").strip()
    if env_id:
        return env_id
    return current_pane_id()


def _resume_argv() -> list[str]:
    scratch = Path.home() / ".config/gpt-cli/scratch-conversation-id"
    try:
        if scratch.is_file() and scratch.read_text().strip():
            return ["gpt", "continue"]
    except OSError:
        pass
    return ["gpt"]


def _pane_info(pane_id: str) -> dict | None:
    herdr = _herdr_bin()
    if not herdr:
        return None
    try:
        p = subprocess.run(
            [herdr, "pane", "get", pane_id],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if p.returncode != 0:
            return None
        return json.loads(p.stdout).get("result", {}).get("pane")
    except (json.JSONDecodeError, subprocess.TimeoutExpired, FileNotFoundError):
        return None


def _release_foreign_agent(pane_id: str) -> None:
    info = _pane_info(pane_id) or {}
    agent = info.get("agent")
    sess = info.get("agent_session") or {}
    if not agent or agent == AGENT_CHATGPT:
        return
    src = sess.get("source")
    if not src or not isinstance(src, str):
        return
    herdr = _herdr_bin()
    if not herdr:
        return
    try:
        subprocess.run(
            [herdr, "pane", "release-agent", pane_id, "--source", src, "--agent", agent],
            capture_output=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def register_chatgpt(
    *,
    pane_id: str | None = None,
    state: str = "idle",
) -> bool:
    """Registra o painel do processo como agente chatgpt (socket HERDR_* in-pane)."""
    if not herdr_client_up():
        return False
    env_pane = os.environ.get("HERDR_PANE_ID", "").strip()
    pid = env_pane or resolve_pane_id(pane_id)
    if not pid:
        return False
    pin_active_pane(pid)
    sid = chatgpt_session_id()
    resume = _resume_argv()

    if not env_pane:
        _release_foreign_agent(pid)

    ok = report_state(
        pid,
        source=SOURCE_CHATGPT,
        agent=AGENT_CHATGPT,
        state=state,
        session_id=sid,
    )
    ok = report_session(
        pid,
        source=SOURCE_CHATGPT,
        agent=AGENT_CHATGPT,
        session_id=sid,
        resume_argv=resume,
    ) or ok

    herdr = _herdr_bin()

    def _metadata() -> None:
        if not herdr:
            return
        try:
            subprocess.run(
                [
                    herdr,
                    "pane",
                    "report-metadata",
                    pid,
                    "--source",
                    SOURCE_CHATGPT,
                    "--display-agent",
                    "ChatGPT",
                    "--title",
                    "ChatGPT Web",
                ],
                capture_output=True,
                timeout=10,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

    threading.Thread(target=_metadata, name="herdr-meta", daemon=True).start()
    return ok


def pick_grok_pane() -> str | None:
    try:
        import subprocess

        p = subprocess.run(
            ["herdr", "pane", "list"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        data = json.loads(p.stdout)
    except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return None
    panes = data.get("result", {}).get("panes", [])
    for pane in panes:
        sess = pane.get("agent_session") or {}
        if sess.get("agent") == "grok":
            return pane.get("pane_id")
    for pane in panes:
        t = (pane.get("terminal_title") or "").lower()
        if "grok" in t and "chatgpt" not in t:
            return pane.get("pane_id")
        if pane.get("display_agent") == "Grok Build":
            return pane.get("pane_id")
    return None


def pick_chatgpt_pane() -> str | None:
    try:
        import subprocess

        p = subprocess.run(
            ["herdr", "pane", "list"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        data = json.loads(p.stdout)
    except (FileNotFoundError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return None
    panes = data.get("result", {}).get("panes", [])

    def _is_chatgpt(p: dict) -> bool:
        sess = p.get("agent_session") or {}
        if sess.get("agent") == "grok":
            return False
        if p.get("agent") == "grok":
            return False
        if sess.get("agent") == "chatgpt":
            return True
        src = (p.get("source") or "").lower()
        if "chatgpt-web" in src or src == "dnorio.chatgpt-web":
            return True
        if p.get("label") == "ChatGPT":
            return True
        if p.get("display_agent") == "ChatGPT" and p.get("agent") not in (
            "grok",
            "codex",
            "copilot",
        ):
            return True
        return False

    chatgpt_agents = [
        p for p in panes if (p.get("agent_session") or {}).get("agent") == AGENT_CHATGPT
    ]
    if chatgpt_agents:
        return chatgpt_agents[0].get("pane_id")
    for pane in panes:
        if _is_chatgpt(pane):
            return pane.get("pane_id")
    return None


def grok_build_session_id() -> str | None:
    active = Path.home() / ".grok/active_sessions.json"
    try:
        items = json.loads(active.read_text())
        if isinstance(items, list) and items:
            sid = items[-1].get("session_id")
            if isinstance(sid, str) and sid.strip():
                return sid.strip()
    except (OSError, json.JSONDecodeError):
        pass
    for key in ("GROK_SESSION_ID", "GROK_BUILD_SESSION_ID"):
        v = os.environ.get(key)
        if v:
            return v
    return None


def chatgpt_session_id() -> str:
    sid_file = Path.home() / ".config/gpt-cli/herdr-chatgpt-session-id"
    try:
        v = sid_file.read_text().strip()
        if v:
            return v
    except OSError:
        pass
    import uuid

    v = f"chatgpt-web-{uuid.uuid4()}"
    try:
        sid_file.write_text(v + "\n")
        sid_file.chmod(0o600)
    except OSError:
        pass
    return v


def sync_grok(*, state: str = "idle") -> bool:
    pane = pick_grok_pane()
    sid = grok_build_session_id()
    if not pane or not sid:
        return False
    ok = report_session(pane, source="herdr:grok", agent="grok", session_id=sid)
    ok = report_state(
        pane, source="herdr:grok", agent="grok", state=state, session_id=sid
    ) or ok
    return ok


def sync_chatgpt(*, state: str = "idle") -> bool:
    pane = pick_chatgpt_pane()
    if not pane:
        return False
    sid = chatgpt_session_id()
    ok = report_state(
        pane,
        source=SOURCE_CHATGPT,
        agent=AGENT_CHATGPT,
        state=state,
        session_id=sid,
    )
    ok = report_session(
        pane,
        source=SOURCE_CHATGPT,
        agent=AGENT_CHATGPT,
        session_id=sid,
        resume_argv=_resume_argv(),
    ) or ok
    return ok


def sync_all(*, state: str = "idle") -> bool:
    return sync_grok(state=state) or sync_chatgpt(state=state)


def main() -> int:
    if len(sys.argv) < 2:
        print(
            "usage: herdr_ipc.py register|sync-all|sync-grok|sync-chatgpt|start-grok [idle|working]",
            file=sys.stderr,
        )
        return 2
    cmd = sys.argv[1]
    if cmd == "start-grok":
        from herdr_grok_start import start_grok  # noqa: WPS433

        return 0 if start_grok() else 1
    state = (sys.argv[2] if len(sys.argv) > 2 else "idle").lower()
    if state not in ("idle", "working", "blocked", "unknown"):
        state = "idle"
    if cmd == "sync-grok":
        return 0 if sync_grok(state=state) else 1
    if cmd == "sync-chatgpt":
        return 0 if sync_chatgpt(state=state) else 1
    if cmd == "register":
        return 0 if register_chatgpt(state=state) else 1
    if cmd == "sync-all":
        return 0 if sync_all(state=state) else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())