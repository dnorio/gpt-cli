from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gpt_doctor as doctor
from gpt_integrations import CdpProbe, HerdrProbe


def test_doctor_soft_ignores_cdp_creds(monkeypatch, capsys):
    monkeypatch.setenv("GPT_DOCTOR_STRICT", "0")
    monkeypatch.setattr(doctor, "_gpty_installed", list)
    monkeypatch.setattr(doctor, "_css_ok", list)
    monkeypatch.setattr(doctor, "_harness_ok", list)
    monkeypatch.setattr(doctor, "_repo_not_versioned_creds", list)
    monkeypatch.setattr(
        doctor,
        "credentials_issues",
        lambda: ["no credentials at ~/.chatgpt/creds.json"],
    )
    monkeypatch.setattr(
        doctor,
        "probe_cdp",
        lambda **k: CdpProbe(False, "http://127.0.0.1:9222", "refused"),
    )
    monkeypatch.setattr(
        doctor,
        "probe_herdr",
        lambda: HerdrProbe(False, False, None, "herdr not on PATH"),
    )

    assert doctor.main() == 0
    out = capsys.readouterr().out
    assert "OK" in out
    assert "warnings" in out


def test_doctor_strict_fails_on_cdp(monkeypatch, capsys):
    monkeypatch.setenv("GPT_DOCTOR_STRICT", "1")
    monkeypatch.setattr(doctor, "_gpty_installed", list)
    monkeypatch.setattr(doctor, "_css_ok", list)
    monkeypatch.setattr(doctor, "_harness_ok", list)
    monkeypatch.setattr(doctor, "_repo_not_versioned_creds", list)
    monkeypatch.setattr(doctor, "credentials_issues", list)
    monkeypatch.setattr(
        doctor,
        "probe_cdp",
        lambda **k: CdpProbe(False, "http://127.0.0.1:9222", "refused"),
    )
    monkeypatch.setattr(
        doctor,
        "probe_herdr",
        lambda: HerdrProbe(True, True, "wC:p1", "ok"),
    )

    assert doctor.main() == 1
    assert "CDP offline" in capsys.readouterr().out