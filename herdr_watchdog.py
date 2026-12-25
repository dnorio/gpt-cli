#!/usr/bin/env python3
"""Keep ChatGPT on the herdr agent list (periodic sync)."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))
from herdr_ipc import set_chatgpt_state, sync_all  # noqa: E402

PID_FILE = _CFG / ".herdr-watchdog.pid"
CHATGPT_BUSY = _CFG / ".herdr-chatgpt-busy"
INTERVAL_IDLE = 10.0
INTERVAL_BUSY = 2.5


def _herdr_up() -> bool:
    try:
        return (
            subprocess.run(
                ["herdr", "status", "client"],
                capture_output=True,
                timeout=4,
            ).returncode
            == 0
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _state() -> str:
    return "working" if CHATGPT_BUSY.is_file() else "idle"


def _restart_if_stale() -> None:
    try:
        pid = int(PID_FILE.read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return
    try:
        os.kill(pid, 15)
    except OSError:
        pass
    PID_FILE.unlink(missing_ok=True)


def _already_running() -> bool:
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid <= 0 or pid == os.getpid():
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "stop":
        try:
            pid = int(PID_FILE.read_text().strip())
            os.kill(pid, 15)
        except (OSError, ValueError):
            pass
        PID_FILE.unlink(missing_ok=True)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "start":
        _restart_if_stale()

    if _already_running():
        return 0

    daemon = len(sys.argv) > 1 and sys.argv[1] == "start"
    if daemon:
        if os.fork() > 0:
            return 0
        os.setsid()
        with open(os.devnull, "w") as devnull:
            os.dup2(devnull.fileno(), sys.stdout.fileno())
            os.dup2(devnull.fileno(), sys.stderr.fileno())
    elif not (len(sys.argv) > 1 and sys.argv[1] == "foreground"):
        print("usage: herdr_watchdog.py start|stop|foreground", file=sys.stderr)
        return 2

    PID_FILE.write_text(str(os.getpid()) + "\n")
    try:
        while True:
            if _herdr_up():
                st = _state()
                if CHATGPT_BUSY.is_file():
                    set_chatgpt_state("working")
                else:
                    set_chatgpt_state("idle")
                sync_all(state=st)
            time.sleep(INTERVAL_BUSY if CHATGPT_BUSY.is_file() else INTERVAL_IDLE)
    finally:
        PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())