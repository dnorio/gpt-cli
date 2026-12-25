#!/usr/bin/env python3
"""Probe harness patch (gpt doctor)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gpty_harness_enhance  # noqa: E402

gpty_harness_enhance.apply()
from gpty.harness.app import HarnessApp  # noqa: E402

assert HarnessApp.can_resume
assert hasattr(HarnessApp, "action_dn_kill")
print("OK")