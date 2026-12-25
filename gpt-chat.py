#!/usr/bin/env python3
"""ChatGPT web — direct REPL (no numeric menu). Parent command: gpt"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))
from gpt_tokens import (  # noqa: E402
    bundle_fresh,
    invalidate_sidecar,
    load_creds,
    token_argv,
    write_sidecar,
)

GPT_MODEL = os.environ.get("GPT_MODEL", "gpt-4o")

CFG = _CFG
SEND_LOCK = CFG / ".send.lock"
SEND_TIMEOUT = 90
ENV_SH = CFG / "env.sh"
CREDS = Path(
    os.environ.get("CHATGPT_CREDENTIALS", str(Path.home() / ".chatgpt" / "creds.json"))
).expanduser()
BIN = Path.home() / "bin"
SCRATCH_FILE = CFG / "scratch-conversation-id"


def _zero_id() -> str | None:
    from gpt_paths import zero_conversation_id

    return zero_conversation_id()


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{BIN}:{env.get('PATH', '')}"
    env["NO_COLOR"] = "1"
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        env.pop(k, None)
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


def _status() -> str:
    parts: list[str] = []
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=2):
            parts.append("CDP")
    except Exception:
        parts.append("no CDP")
    if not CREDS.is_file():
        return f"{' · '.join(parts)} · no creds (/sync)"
    try:
        d = json.loads(CREDS.read_text())
    except (OSError, json.JSONDecodeError):
        return f"{' · '.join(parts)} · bad creds (/sync)"
    if d.get("auth") and d.get("cookie"):
        if d.get("chatreq") and d.get("turnstile") and d.get("proof"):
            parts.append("ready")
        else:
            parts.append("sync bundle (/sync)")
    else:
        parts.append("login (/sync)")
    return " · ".join(parts)


def _run(argv: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv, env=_env(), text=True, capture_output=True, timeout=timeout
    )


def _list_threads() -> list[tuple[str, str]]:
    p = _run([str(BIN / "gpt-list")], timeout=90)
    if p.returncode != 0:
        return []
    rows: list[tuple[str, str]] = []
    for line in p.stdout.splitlines():
        if "\t" in line:
            a, b = line.split("\t", 1)
            rows.append((a.strip(), b.strip()))
    return rows


def _pick_by_name(q: str) -> tuple[str, str] | None:
    q = q.strip().lower()
    for uid, title in _list_threads():
        if q in title.lower() or q in uid.lower():
            return uid, title
    return None


CHATGPT_BUSY = CFG / ".herdr-chatgpt-busy"


def _herdr_state(state: str) -> None:
    try:
        sys.path.insert(0, str(CFG))
        from herdr_ipc import sync_chatgpt  # noqa: WPS433

        if state == "working":
            CHATGPT_BUSY.touch()
        else:
            CHATGPT_BUSY.unlink(missing_ok=True)
        sync_chatgpt(state=state)
    except Exception:
        pass


def _refresh_bundle(*, auto: bool = False) -> bool:
    argv = [sys.executable, str(CFG / "gpt-sync-cdp.py")]
    if auto:
        argv.append("--auto")
    else:
        argv.extend(["--no-reload", "--wait", "18"])
    p = _run(argv, timeout=120 if auto else 75)
    if p.stderr:
        sys.stderr.write(p.stderr)
    if p.stdout:
        sys.stderr.write(p.stdout)
    return bundle_fresh(load_creds(CREDS))


def _ensure_tokens() -> list[str]:
    if bundle_fresh(load_creds(CREDS)):
        write_sidecar(CREDS)
        return token_argv(CREDS)
    print("bundle velho/ausente — sync CDP…", file=sys.stderr)
    if _refresh_bundle(auto=False):
        return token_argv(CREDS)
    print("bundle ainda fraco — sync --auto (Chrome)…", file=sys.stderr)
    if _refresh_bundle(auto=True):
        return token_argv(CREDS)
    print("no fresh bundle; send without --tokens may be slow or fail. /sync", file=sys.stderr)
    return []


def _load_scratch() -> tuple[str, str] | None:
    try:
        cid = SCRATCH_FILE.read_text().strip()
    except OSError:
        return None
    if cid:
        return cid, "CLI scratch"
    return None


def _save_scratch(conv_id: str) -> None:
    try:
        SCRATCH_FILE.write_text(conv_id.strip() + "\n")
        SCRATCH_FILE.chmod(0o600)
    except OSError:
        pass


def _send(conv_id: str | None, title: str, msg: str) -> tuple[int, str | None]:
    """Retorna (code, novo_conv_id se criado)."""
    if len(msg) > 8000:
        print("mensagem longa demais", file=sys.stderr)
        return 1, None
    py = os.environ.get(
        "GPT_PYTHON", str(Path.home() / ".local/share/uv/tools/gpty/bin/python")
    )
    if not Path(py).is_file():
        py = shutil.which("python3") or "python3"

    SEND_LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock_f = SEND_LOCK.open("w")
    try:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("outro send em andamento — espera ou gpt-kill", file=sys.stderr)
        lock_f.close()
        return 1, None

    new_conv: str | None = None
    try:
        tok = _ensure_tokens()
        argv = [
            py,
            "-m",
            "gpty.main",
            "--credentials",
            str(CREDS),
            "--model",
            GPT_MODEL,
            *tok,
            "--no-images",
            "send",
        ]
        if conv_id:
            argv.extend(["--conversation-id", conv_id])
        else:
            argv.append("--json")
        argv.append(msg)
        _herdr_state("working")
        proc = subprocess.Popen(
            argv,
            env=_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        try:
            out, err = proc.communicate(timeout=SEND_TIMEOUT)
        except subprocess.TimeoutExpired:
            print(f"timeout {SEND_TIMEOUT}s — gpt-kill", file=sys.stderr)
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                proc.kill()
            subprocess.run([str(BIN / "gpt-kill")], capture_output=True, timeout=10)
            _herdr_state("idle")
            zid = _zero_id()
            if zid and conv_id == zid:
                print("Pinned thread may be stuck generating — /new or cancel in the browser", file=sys.stderr)
            return 1, None
        if err and "error:" in err:
            print(err.strip(), file=sys.stderr)
        if out:
            if not conv_id:
                try:
                    payload = json.loads(out)
                    new_conv = payload.get("conversation_id") or payload.get(
                        "conversationId"
                    )
                    text = payload.get("text") or payload.get("reply") or ""
                    if text:
                        sys.stdout.write(
                            text if text.endswith("\n") else text + "\n"
                        )
                except json.JSONDecodeError:
                    sys.stdout.write(out if out.endswith("\n") else out + "\n")
            else:
                sys.stdout.write(out if out.endswith("\n") else out + "\n")
        code = proc.returncode
        if code != 0 and tok:
            invalidate_sidecar(CREDS)
        _herdr_state("idle")
        return (code if code is not None else 1), new_conv
    finally:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
        lock_f.close()


def _sync() -> None:
    p = _run([sys.executable, str(CFG / "gpt-sync-cdp.py"), "--no-reload", "--wait", "25"], timeout=90)
    data = load_creds(CREDS)
    if not bundle_fresh(data):
        p2 = _run([sys.executable, str(CFG / "gpt-sync-cdp.py"), "--auto"], timeout=180)
        if p2.stdout:
            print(p2.stdout.strip())
        if p2.stderr:
            print(p2.stderr.strip(), file=sys.stderr)
        return
    if p.stdout:
        print(p.stdout.strip())
    if p.stderr:
        print(p.stderr.strip(), file=sys.stderr)


def _help() -> None:
    print(
        """Commands:
  /sync          creds + bundle (Chrome CDP)
  /kill          kill stuck gpty (same as gpt-kill)
  /threads       list conversations
  /thread <name> switch thread (e.g. /thread zero)
  /new           new conversation (does not change Project Zero)
  /help

Ctrl+C or /quit to exit."""
    )


def _initial_thread() -> tuple[str | None, str]:
    env_conv = os.environ.get("GPT_CONV_ID", "").strip()
    if env_conv:
        return env_conv, env_conv[:12] + "…" if len(env_conv) > 12 else env_conv
    scratch = _load_scratch()
    if scratch:
        return scratch
    return None, "new (first message creates thread)"


def main() -> int:
    conv_id, title = _initial_thread()
    bar = f"╭─ {title} ─╮"
    print(bar)
    print(f"│ {_status()}")
    print("╰" + "─" * (len(bar) - 2) + "╯\n")

    while True:
        try:
            line = input("chatgpt› ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        low = line.lower()
        if low in ("/quit", "/q", "/exit"):
            break
        if low == "/help":
            _help()
            continue
        if low == "/sync":
            _sync()
            print(_status())
            continue
        if low == "/kill":
            subprocess.run([str(BIN / "gpt-kill")])
            continue
        if low == "/threads":
            for i, (_, t) in enumerate(_list_threads()[:30], 1):
                print(f"  {t}")
            continue
        if low == "/new":
            conv_id, title = None, "new (first message creates thread)"
            print("→ new conversation")
            continue
        if low.startswith("/thread "):
            q = line.split(maxsplit=1)[1].strip()
            if q.lower() in ("zero", "project zero", "pz"):
                zid = _zero_id()
                if not zid:
                    print("set GPT_ZERO_CONV_ID in env.sh")
                    continue
                conv_id, title = zid, "pinned thread"
                print(f"→ {title}")
                continue
            pick = _pick_by_name(q)
            if not pick:
                print("thread not found")
                continue
            conv_id, title = pick
            print(f"→ {title}")
            continue
        code, new_id = _send(conv_id, title, line)
        if new_id:
            conv_id, title = new_id, "CLI scratch"
            _save_scratch(new_id)
            print(f"↳ thread {new_id[:8]}… saved to scratch", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())