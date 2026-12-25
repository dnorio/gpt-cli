"""Regression: gpty patches (@work on _send, harness can_resume)."""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("gpty") is None,
    reason="gpty not installed",
)


@pytest.fixture(autouse=True)
def _path():
    sys.path.insert(0, str(ROOT))
    yield
    sys.path[:] = [p for p in sys.path if p != str(ROOT)]


def test_chat_send_has_textual_work_wrapper():
    import gpty_enhance

    importlib.reload(gpty_enhance)
    gpty_enhance._APPLIED = False
    gpty_enhance.apply()
    from gpty.chat_tui import ChatApp

    f = ChatApp._send
    assert not __import__("inspect").iscoroutinefunction(f), "must use @work, not a raw coroutine"


def test_harness_history_can_resume():
    import gpty_harness_enhance

    importlib.reload(gpty_harness_enhance)
    gpty_harness_enhance._APPLIED = False
    gpty_harness_enhance.apply()
    from gpty.harness.app import HarnessApp
    from gpty.workspace import WorkspaceApp

    assert HarnessApp.can_resume is True
    assert WorkspaceApp._read_archive.__name__ == "_read_archive_resume"