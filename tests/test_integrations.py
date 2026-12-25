from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gpt_integrations import credentials_issues, probe_cdp


def test_probe_cdp_ok(monkeypatch):
    class FakeResp:
        def read(self):
            return b'{"Browser": "Chrome/131"}'

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: FakeResp())
    p = probe_cdp()
    assert p.ok
    assert "Chrome" in p.detail


def test_credentials_issues_missing(tmp_path, monkeypatch):
    missing = tmp_path / "nope.json"
    monkeypatch.setenv("CHATGPT_CREDENTIALS", str(missing))
    issues = credentials_issues()
    assert issues and "sem credenciais" in issues[0]