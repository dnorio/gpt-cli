#!/usr/bin/env python3
"""Smoke: gpty upstream + gpt-cli patches + local creds + CDP + Herdr."""
from __future__ import annotations

import os
import subprocess
import sys

from gpt_integrations import (
    credentials_issues,
    probe_cdp,
    probe_herdr,
)
from gpt_paths import gpty_python_default, package_root

CFG = package_root()


def _gpty_python() -> str:
    py = gpty_python_default()
    return str(py) if py.is_file() else sys.executable


def _gpty_installed() -> list[str]:
    probe = subprocess.run(
        [_gpty_python(), "-c", "import gpty; print(gpty.__file__)"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if probe.returncode != 0:
        return [
            "gpty package not importable — install: uv tool install gpty (or set GPT_PYTHON)"
        ]
    return []


def _css_ok() -> list[str]:
    errs: list[str] = []
    probe = subprocess.run(
        [_gpty_python(), str(CFG / "scripts" / "doctor_probe_css.py")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if probe.returncode != 0:
        tail = (probe.stderr or probe.stdout or "").strip().splitlines()[-3:]
        return [f"gpty CSS: {' | '.join(tail)}"]
    if "#composer TextArea" in (probe.stdout or ""):
        errs.append("CSS: selector #composer TextArea still present")
    out = (probe.stdout or "").strip()
    if out.startswith("OK"):
        parts = out.split(maxsplit=2)
        if len(parts) >= 2 and parts[1] not in ("[]", ""):
            errs.append(f"CSS: invalid vars {parts[1]}")
    return errs


def _harness_ok() -> list[str]:
    errs: list[str] = []
    system = CFG / "harness" / "SYSTEM.md"
    if not system.is_file():
        errs.append("missing harness/SYSTEM.md")
    body = system.read_text(encoding="utf-8", errors="replace")
    if "OUTPUT PROTOCOL" not in body or "# Workspace" not in body:
        errs.append("harness/SYSTEM.md incomplete")
    probe = subprocess.run(
        [_gpty_python(), str(CFG / "scripts" / "doctor_probe_harness.py")],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if probe.returncode != 0:
        tail = (probe.stderr or probe.stdout or "").strip().splitlines()[-2:]
        errs.append(f"harness enhance: {' | '.join(tail)}")
    return errs


def _repo_not_versioned_creds() -> list[str]:
    """Ensure this checkout does not ship secrets."""
    bad_names = {
        "creds.json",
        "tokens.json",
        ".env",
        ".auth-server-token",
    }
    found = [p.name for p in CFG.rglob("*") if p.name in bad_names and p.is_file()]
    if found:
        return [f"sensitive files in tree: {', '.join(sorted(set(found)))}"]
    return []


def _strict_runtime() -> bool:
    return os.environ.get("GPT_DOCTOR_STRICT", "").strip().lower() in (
        "1",
        "yes",
        "true",
    )


def main() -> int:
    strict = _strict_runtime()
    hard: list[str] = []
    soft: list[str] = []

    hard.extend(_gpty_installed())
    hard.extend(_css_ok())
    hard.extend(_harness_ok())
    hard.extend(_repo_not_versioned_creds())

    creds = credentials_issues()
    soft.extend(creds)

    cdp = probe_cdp()
    if not cdp.ok:
        soft.append(f"CDP offline ({cdp.endpoint}): {cdp.detail}")

    herdr = probe_herdr()
    if not herdr.ok:
        soft.append(f"Herdr: {herdr.detail}")
    elif not herdr.chatgpt_agent_listed:
        soft.append("Herdr: chatgpt agent missing — gpt layout / gpt restart")
    elif not herdr.chatgpt_pane:
        soft.append("Herdr: no ChatGPT pane — plugin dnorio.chatgpt-web")

    issues = hard + (soft if strict else [])
    if issues:
        print("gpt doctor: FAILED")
        for line in hard:
            print(f"  - {line}")
        if soft and not strict:
            print("  warnings (set GPT_DOCTOR_STRICT=1 to fail):")
            for line in soft:
                print(f"    · {line}")
        elif soft:
            for line in soft:
                print(f"  - {line}")
        return 1

    print("gpt doctor: OK")
    print(f"  gpty: {_gpty_python()}")
    print(f"  gpt-cli: {CFG} (patches gpty_enhance / gpty_harness_enhance)")
    if cdp.ok:
        print(f"  CDP: {cdp.detail}")
    elif soft:
        print(f"  CDP: offline ({cdp.detail})")
    if herdr.ok:
        print(f"  Herdr: chatgpt pane {herdr.chatgpt_pane}")
    elif soft:
        print(f"  Herdr: {herdr.detail}")
    if soft and not strict:
        print("  warnings:")
        for line in soft:
            print(f"    · {line}")
    print("  gpt · gpt chat · gpt restart · gpt sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())