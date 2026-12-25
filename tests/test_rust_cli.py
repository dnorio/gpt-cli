"""Regression: Rust `gpt` binary (cargo-built or installed)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _gpt_bin() -> Path:
    release = ROOT / "target" / "release" / "gpt"
    if release.is_file():
        return release
    debug = ROOT / "target" / "debug" / "gpt"
    if debug.is_file():
        return debug
    which = subprocess.run(["which", "gpt"], capture_output=True, text=True)
    if which.returncode == 0:
        return Path(which.stdout.strip())
    pytest_skip = "gpt binary missing — run cargo build -p gpt-cli"
    raise RuntimeError(pytest_skip)


def test_gpt_dry_run_subcommands():
    import pytest

    try:
        gpt = _gpt_bin()
    except RuntimeError as exc:
        pytest.skip(str(exc))

    env = {**os.environ, "GPT_DRY_RUN": "1", "GPT_CLI_CFG": str(ROOT)}
    for args in ([], ["chat"], ["sync", "--no-reload"], ["doctor"], ["probe"], ["list"]):
        r = subprocess.run([str(gpt), *args], env=env, capture_output=True, text=True)
        assert r.returncode == 0, (args, r.stderr)
        assert "gpt-dry-run" in (r.stderr or "")


def test_rust_doctor_harness_system_present():
    import pytest

    system = ROOT / "harness" / "SYSTEM.md"
    if not system.is_file():
        pytest.fail("harness/SYSTEM.md missing")

    try:
        gpt = _gpt_bin()
    except RuntimeError as exc:
        pytest.skip(str(exc))

    env = {
        **os.environ,
        "GPT_CLI_CFG": str(ROOT),
        "GPT_DOCTOR_STRICT": "0",
        "CHATGPT_CREDENTIALS": str(ROOT / "tests" / "fixtures" / "no-such-creds.json"),
    }
    r = subprocess.run([str(gpt), "doctor"], env=env, capture_output=True, text=True)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "gpt doctor: OK" in out