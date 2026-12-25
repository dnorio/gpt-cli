#!/usr/bin/env python3
"""Single TUI — ChatGPT web (gpty). Parent command: gpt"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import termios
import tty
from pathlib import Path

CFG = Path.home() / ".config" / "gpt-cli"
ENV_SH = CFG / "env.sh"
CREDS = Path(
    os.environ.get("CHATGPT_CREDENTIALS", str(Path.home() / ".chatgpt" / "creds.json"))
).expanduser()
BIN = Path.home() / "bin"
ZERO_HINT = "zero"


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{BIN}:{env.get('PATH', '')}"
    env["NO_COLOR"] = "1"
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
        env.pop(k, None)
    if ENV_SH.is_file():
        # shell export → minimal parse via bash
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


def _run(
    argv: list[str],
    *,
    input_text: str | None = None,
    timeout: int | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        argv,
        env=_env(),
        text=True,
        capture_output=True,
        input=input_text,
        timeout=timeout,
    )


def _cdp_ok() -> bool:
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:9222/json/version", timeout=2):
            return True
    except Exception:
        return False


def _creds_ok() -> tuple[bool, str]:
    if not CREDS.is_file():
        return False, "no creds"
    try:
        data = json.loads(CREDS.read_text())
    except (OSError, json.JSONDecodeError):
        return False, "invalid creds"
    if not data.get("auth") or not data.get("cookie"):
        return False, "missing auth/cookie"
    bundle = bool(data.get("chatreq") and data.get("turnstile") and data.get("proof"))
    return True, "bundle ok" if bundle else "auth ok (weak bundle)"


def _clear() -> None:
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def _pause(msg: str = "Enter…") -> None:
    try:
        input(msg)
    except (EOFError, KeyboardInterrupt):
        print()


def _one_key(prompt: str, choices: str) -> str:
    print(prompt, end="", flush=True)
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        while True:
            ch = sys.stdin.read(1).lower()
            if ch in ("\x03", "\x04"):
                raise KeyboardInterrupt
            if ch in choices.lower():
                print(ch)
                return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _header() -> None:
    cdp = "CDP ok" if _cdp_ok() else "CDP off"
    ok, cred = _creds_ok()
    cred_s = cred if ok else cred
    print("ChatGPT Web (chatgpt.com) — not Codex")
    print(f"  {cdp}  |  {cred_s}")
    print()


def _sync() -> None:
    print("Sync Chrome…")
    p = _run([str(BIN / "gpt-sync")], timeout=120)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    if p.returncode != 0:
        print(f"(exit {p.returncode})")


def _sync_sniff() -> None:
    print("Open the ChatGPT tab. Send a short message NOW, then press Enter here.")
    print("Listening up to 60s…")
    p = _run(
        [str(BIN / "gpt-sync"), "--sniff-send", "--no-reload", "--wait", "60"],
        timeout=90,
    )
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)


def _list_threads(limit: int = 25) -> list[tuple[str, str]]:
    p = _run([str(BIN / "gpt-list")], timeout=90)
    if p.returncode != 0:
        sys.stderr.write(p.stderr or "gpt-list failed\n")
        return []
    rows: list[tuple[str, str]] = []
    for line in p.stdout.splitlines():
        if "\t" not in line:
            continue
        uid, title = line.split("\t", 1)
        rows.append((uid.strip(), title.strip()))
        if len(rows) >= limit:
            break
    return rows


def _pick_thread(rows: list[tuple[str, str]]) -> tuple[str, str] | None:
    if not rows:
        print("No threads — run Sync.")
        return None
    print()
    for i, (_, title) in enumerate(rows, 1):
        print(f"  {i:2}. {title[:70]}")
    print("  0. back")
    print()
    raw = input("Thread [#]: ").strip()
    if raw in ("", "0"):
        return None
    try:
        idx = int(raw)
    except ValueError:
        return None
    if idx < 1 or idx > len(rows):
        return None
    return rows[idx - 1]


def _send(conv_id: str, title: str, msg: str) -> None:
    py = os.environ.get("GPT_PYTHON", str(Path.home() / ".local/share/uv/tools/gpty/bin/python"))
    if not Path(py).is_file():
        py = shutil.which("python3") or "python3"
    env = _env()
    tok: list[str] = []
    try:
        data = json.loads(CREDS.read_text())
        if data.get("turnstile") and data.get("chatreq") and data.get("proof"):
            tok = ["--tokens", str(CREDS)]
    except OSError:
        pass
    argv = [
        py,
        "-m",
        "gpty.main",
        "--credentials",
        str(CREDS),
        *tok,
        "--no-images",
        "send",
        "--conversation-id",
        conv_id,
        msg,
    ]
    print(f"\n[{title}]\n", flush=True)
    try:
        proc = subprocess.Popen(
            argv,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        out, err = proc.communicate(timeout=300)
    except subprocess.TimeoutExpired:
        print("Timeout 5min — run gpt-kill if stuck.")
        return
    if err and "error:" in err:
        print(err.strip())
    if out:
        print(out, end="" if out.endswith("\n") else "\n")
    elif proc.returncode != 0 and not err:
        print(f"Failed (exit {proc.returncode}). Try sync-sniff (menu 2).")


def _chat_loop(conv_id: str, title: str) -> None:
    print(f"\n── {title} ──  (/quit sai)\n")
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line in ("/quit", "/q", "/exit"):
            break
        if line == "/sync":
            _sync_sniff()
            continue
        _send(conv_id, title, line)


def _zero_id() -> str | None:
    from gpt_paths import zero_conversation_id

    return zero_conversation_id()


def _open_zero() -> None:
    zid = _zero_id()
    rows = _list_threads()
    for uid, title in rows:
        if (zid and zid == uid) or ZERO_HINT in title.lower():
            _chat_loop(uid, title)
            return
    if zid:
        _chat_loop(zid, "pinned thread")
        return
    print("set GPT_ZERO_CONV_ID in env.sh")


def _menu_chat() -> None:
    rows = _list_threads()
    pick = _pick_thread(rows)
    if pick:
        _chat_loop(pick[0], pick[1])


def _herdr_open() -> None:
    herdr = os.environ.get("HERDR_BIN_PATH", shutil.which("herdr") or "")
    if not herdr:
        print("herdr not on PATH")
        return
    subprocess.run(
        [
            herdr,
            "plugin",
            "pane",
            "open",
            "--plugin",
            "dnorio.chatgpt-web",
            "--entrypoint",
            "app",
        ],
        env=_env(),
    )


def _autobootstrap() -> None:
    boot = CFG / "gpt-autobootstrap.py"
    if not boot.is_file():
        return
    sys.stderr.write("Preparing session…\n")
    sys.stderr.flush()
    subprocess.run(
        [sys.executable, str(boot), "--quiet", "--no-pane"],
        cwd=str(CFG),
        env=_env(),
    )


def main() -> int:
    if not shutil.which(str(BIN / "gpt-sync")):
        print("Install gpty + wrappers (install.sh / ~/bin)", file=sys.stderr)
        return 1

    if os.environ.get("GPT_SKIP_BOOT") != "1":
        _autobootstrap()

    while True:
        _clear()
        _header()
        print("  1  Sync session (Chrome CDP)")
        print("  2  Sync bundle (message in tab → gpt-go)")
        print("  3  Chat — pick thread")
        print("  4  Chat — Project Zero")
        print("  5  List threads (text)")
        print("  h  Open Herdr pane (if configured)")
        print("  q  Quit")
        print()
        try:
            k = _one_key("Choice: ", "12345hq")
        except KeyboardInterrupt:
            print()
            return 0

        if k == "q":
            return 0
        if k == "1":
            _sync()
            _pause()
        elif k == "2":
            _sync_sniff()
            _pause()
        elif k == "3":
            _menu_chat()
        elif k == "4":
            _open_zero()
        elif k == "5":
            for _, title in _list_threads():
                print(title)
            _pause()
        elif k == "h":
            _herdr_open()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())