"""Integração CDP (Chrome) + Herdr — health, sync suave, sem secrets no repo."""
from __future__ import annotations

import json
import os
import subprocess
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from gpt_paths import credentials_path, gpty_python_default, package_root


@dataclass(frozen=True, slots=True)
class CdpProbe:
    ok: bool
    endpoint: str
    detail: str


@dataclass(frozen=True, slots=True)
class HerdrProbe:
    ok: bool
    chatgpt_agent_listed: bool
    chatgpt_pane: str | None
    detail: str


def cdp_endpoint() -> str:
    return os.environ.get("CHATGPT_CDP", "http://127.0.0.1:9222").rstrip("/")


def probe_cdp(*, timeout: float = 2.5) -> CdpProbe:
    url = f"{cdp_endpoint()}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
        browser = str(data.get("Browser", "chrome"))
        return CdpProbe(True, cdp_endpoint(), browser[:100])
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return CdpProbe(False, cdp_endpoint(), str(exc)[:160])


def probe_herdr() -> HerdrProbe:
    if not _which("herdr"):
        return HerdrProbe(False, False, None, "herdr não no PATH")
    try:
        st = subprocess.run(
            ["herdr", "status", "client"],
            capture_output=True,
            timeout=8,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return HerdrProbe(False, False, None, str(exc))

    if st.returncode != 0:
        return HerdrProbe(False, False, None, "client offline")

    listed = subprocess.run(
        ["herdr", "agent", "list"],
        capture_output=True,
        text=True,
        timeout=12,
    )
    agents = listed.stdout or ""
    has = '"chatgpt"' in agents
    pane: str | None = None
    try:
        import sys

        sys.path.insert(0, str(package_root()))
        from herdr_ipc import pick_chatgpt_pane

        pane = pick_chatgpt_pane()
    except Exception:
        pane = None
    return HerdrProbe(True, has, pane, "ok")


def _which(cmd: str) -> bool:
    from shutil import which

    return which(cmd) is not None


def credentials_issues() -> list[str]:
    """Checa credenciais locais (~/.chatgpt), não o repositório."""
    issues: list[str] = []
    p = credentials_path()
    if not p.is_file():
        issues.append(f"sem credenciais em {p} (gpt sync)")
        return issues
    try:
        if p.stat().st_mode & 0o077:
            issues.append(f"{p} permissão aberta (chmod 600)")
    except OSError:
        issues.append(f"não leu {p}")
        return issues

    import sys

    sys.path.insert(0, str(package_root()))
    from gpt_tokens import bundle_complete, bundle_fresh, load_creds

    data = load_creds(p)
    if not data or not data.get("auth"):
        issues.append("creds sem auth — gpt sync")
    elif not bundle_fresh(data):
        if bundle_complete(data):
            issues.append("bundle sentinel velho — sync automático ou gpt sync")
        else:
            issues.append("bundle incompleto — manda msg no ChatGPT + gpt sync")
    return issues


def sync_creds_if_stale(*, _wait: bool = False) -> int:
    """Roda gpt-sync-cdp quando bundle/auth fraco e CDP responde."""
    if os.environ.get("GPT_AUTO_SYNC", "1").strip() in ("0", "false", "no"):
        return 0
    issues = credentials_issues()
    if not issues:
        return 0
    stale = any(
        "velho" in x or "incompleto" in x or "sem credenciais" in x or "sem auth" in x
        for x in issues
    )
    if not stale:
        return 0
    if not probe_cdp().ok:
        return 1
    py = gpty_python_default()
    if not py.is_file():
        py = Path(os.environ.get("GPT_PYTHON", "python3"))
    argv = [
        str(py),
        str(package_root() / "gpt-sync-cdp.py"),
        "--no-reload",
        "--wait",
        "15",
    ]
    try:
        p = subprocess.run(argv, capture_output=True, timeout=120, check=False)
        return p.returncode
    except (OSError, subprocess.TimeoutExpired):
        return 1


def sync_creds_background_if_needed() -> None:
    if os.environ.get("GPT_AUTO_SYNC", "1").strip() in ("0", "false", "no"):
        return

    def _run() -> None:
        sync_creds_if_stale(_wait=True)

    threading.Thread(target=_run, name="gpt-cdp-sync", daemon=True).start()


def herdr_register_idle() -> bool:
    try:
        import sys

        sys.path.insert(0, str(package_root()))
        from herdr_ipc import herdr_client_up, register_chatgpt

        if not herdr_client_up():
            return False
        return bool(register_chatgpt(state="idle"))
    except Exception:
        return False


def preflight_summary() -> dict[str, object]:
    return {
        "cdp": probe_cdp(),
        "herdr": probe_herdr(),
        "creds_issues": credentials_issues(),
        "gpty_python": str(gpty_python_default()),
    }