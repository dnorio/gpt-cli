#!/usr/bin/env python3
"""HERDR_* + status do agente chatgpt."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(CFG))


def main() -> int:
    from herdr_ipc import herdr_client_up, herdr_env_status, register_chatgpt

    st = herdr_env_status()
    for key in sorted(st):
        print(f"{key}={st[key]}")

    if not herdr_client_up():
        return 1

    if "--register" in sys.argv:
        ok = register_chatgpt(state="idle")
        print(f"register={'ok' if ok else 'fail'}")
        if not ok:
            return 1

    p = subprocess.run(
        ["herdr", "agent", "list"],
        capture_output=True,
        text=True,
        timeout=12,
    )
    try:
        agents = json.loads(p.stdout)["result"]["agents"]
        ids = [a["agent"] for a in agents]
        print(f"herdr_agents={','.join(ids)}")
        print(f"chatgpt_in_list={'yes' if 'chatgpt' in ids else 'no'}")
    except (json.JSONDecodeError, KeyError, TypeError):
        print("herdr_agents=?")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())