#!/usr/bin/env python3
"""Política de bundle sentinel: --tokens só se fresco (one-shot no gpty)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

DEFAULT_MAX_AGE = 90.0
SIDECAR_NAME = "tokens.json"


def sidecar_path(creds_path: Path | str) -> Path:
    return Path(creds_path).expanduser().parent / SIDECAR_NAME


def write_sidecar(creds_path: Path | str) -> Path | None:
    """Bundle one-shot num arquivo só de sentinel (não reusar creds.json inteiro)."""
    data = load_creds(creds_path)
    if not bundle_complete(data):
        return None
    out = sidecar_path(creds_path)
    bundle = {
        k: data[k]
        for k in (
            "issued_at",
            "chatreq",
            "turnstile",
            "proof",
            "headers",
            "expires_at",
            "expire_at",
        )
        if k in data
    }
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(bundle, indent=2) + "\n")
    tmp.chmod(0o600)
    tmp.replace(out)
    out.chmod(0o600)
    return out


def invalidate_sidecar(creds_path: Path | str) -> None:
    p = sidecar_path(creds_path)
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


def load_creds(path: Path | str) -> dict | None:
    p = Path(path).expanduser()
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def bundle_complete(data: dict | None) -> bool:
    if not data:
        return False
    return bool(data.get("chatreq") and data.get("turnstile") and data.get("proof"))


def bundle_fresh(data: dict | None, *, max_age: float = DEFAULT_MAX_AGE) -> bool:
    if not bundle_complete(data):
        return False
    issued = float(data.get("issued_at") or 0)
    if issued <= 0:
        return False
    return (time.time() - issued) <= max_age


def token_argv(creds_path: Path | str, *, max_age: float = DEFAULT_MAX_AGE) -> list[str]:
    cp = Path(creds_path).expanduser()
    data = load_creds(cp)
    if not bundle_fresh(data, max_age=max_age):
        return []
    sc = sidecar_path(cp)
    if not sc.is_file() or sc.stat().st_mtime < cp.stat().st_mtime:
        write_sidecar(cp)
    if sc.is_file():
        return ["--tokens", str(sc)]
    return []


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: gpt_tokens.py argv|fresh|age <creds.json>", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    path = Path(sys.argv[2] if len(sys.argv) > 2 else Path.home() / ".chatgpt" / "creds.json")
    data = load_creds(path)
    if cmd == "argv":
        print(" ".join(token_argv(path)))
        return 0
    if cmd == "fresh":
        print("yes" if bundle_fresh(data) else "no")
        return 0 if bundle_fresh(data) else 1
    if cmd == "age":
        if not data or not data.get("issued_at"):
            print("-1")
            return 0
        print(int(time.time() - float(data["issued_at"])))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())