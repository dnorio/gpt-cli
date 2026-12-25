from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def ws(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GPT_WORKSPACE", str(tmp_path))
    f = tmp_path / "hello.txt"
    f.write_text("oi\n", encoding="utf-8")
    return tmp_path


def test_expand_at_ref(ws: Path):
    import sys

    sys.path.insert(0, str(ROOT))
    from gpt_local_context import expand_at_refs

    text, inc = expand_at_refs("veja @hello.txt")
    assert "oi" in text
    assert inc


def test_slash_cat(ws: Path):
    import sys

    sys.path.insert(0, str(ROOT))
    from gpt_local_context import try_slash_local

    ok, body, _msg = try_slash_local("/cat hello.txt")
    assert ok and body and "oi" in body


def test_path_outside_workspace_blocked(ws: Path, monkeypatch):
    import sys

    sys.path.insert(0, str(ROOT))
    from gpt_local_context import resolve_in_workspace

    with pytest.raises(PermissionError):
        resolve_in_workspace("/etc/passwd")