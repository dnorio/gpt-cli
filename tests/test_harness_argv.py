"""Regressão: --model antes do subcomando harness (gpty argparse)."""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def cfg_path(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("GPT_WORKSPACE", str(ROOT))
    monkeypatch.setenv("GPT_MODEL", "gpt-4o")
    monkeypatch.setenv("CHATGPT_CREDENTIALS", "/tmp/fake-creds.json")
    return ROOT


def test_harness_argv_model_before_subcommand(cfg_path, monkeypatch):
    from conftest import load_module

    from gpt_launch import env_dict

    h = load_module("gpt_harness_interactive", "gpt-harness-interactive.py")
    build_harness_argv = h.build_harness_argv

    monkeypatch.setattr(
        "gpt_launch.token_args",
        lambda *a, **k: [],
    )
    argv = build_harness_argv(env_dict(), cfg=cfg_path, tokens=[])
    harness_i = argv.index("harness")
    model_i = argv.index("--model")
    assert model_i < harness_i
    assert argv[model_i + 1] == "gpt-4o"


def test_harness_argv_has_workspace_and_system(cfg_path, monkeypatch):
    from conftest import load_module

    from gpt_launch import env_dict

    h = load_module("gpt_harness_interactive", "gpt-harness-interactive.py")
    build_harness_argv = h.build_harness_argv

    monkeypatch.setattr("gpt_launch.token_args", lambda *a, **k: [])
    argv = build_harness_argv(env_dict(), cfg=cfg_path, tokens=[])
    assert "harness" in argv
    assert "--workspace" in argv
    assert "--system" in argv
    assert str(cfg_path / "harness" / "SYSTEM.md") in argv