#!/usr/bin/env python3
"""Probe CSS gpty + patch gpt-cli (gpt doctor)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gpty_enhance  # noqa: E402

gpty_enhance.apply()
from gpty.aurora import Palette  # noqa: E402
from gpty.chat_tui import ChatApp  # noqa: E402

vars_ok = set(Palette().variables)
bad = sorted(
    r
    for r in re.findall(r"\$([\w-]+)", ChatApp.CSS)
    if r.startswith("g-") and r not in vars_ok
)
print("OK", bad, "#composer TextArea" in ChatApp.CSS)