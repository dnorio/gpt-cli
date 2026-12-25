r"""Regressão: wrapper bash com set -u (gpt sem args não pode explodir em $1)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GPT = ROOT / "bin" / "gpt"


def _run_gpt(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GPT_DRY_RUN"] = "1"
    env["GPT_CLI_CFG"] = str(ROOT)
    env["HOME"] = env.get("HOME", str(Path.home()))
    return subprocess.run(
        ["bash", "-ueo", "pipefail", str(GPT), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
        check=False,
    )


def test_gpt_zero_args_no_unbound_variable() -> None:
    p = _run_gpt()
    assert p.returncode == 0, p.stderr
    assert "harness-interactive" in p.stdout


def test_gpt_help() -> None:
    p = _run_gpt("--help")
    assert p.returncode == 0
    assert "agente" in p.stdout


def test_gpt_chat_dry() -> None:
    p = _run_gpt("chat")
    assert p.returncode == 0
    assert "interactive" in p.stdout


def test_gpt_doctor_from_repo_cfg() -> None:
    env = os.environ.copy()
    env["GPT_CLI_CFG"] = str(ROOT)
    # doctor usa path fixo em gpt_doctor CFG = parent — rodar como módulo
    p = subprocess.run(
        [os.environ.get("GPT_PYTHON", "python3"), str(ROOT / "gpt_doctor.py")],
        capture_output=True,
        text=True,
        env={**env, "PYTHONPATH": str(ROOT)},
        timeout=60,
        check=False,
    )
    assert "doctor" in (p.stdout + p.stderr).lower()