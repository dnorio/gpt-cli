#!/usr/bin/env python3
"""Wrapper: Herdr cwd = plugin root."""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parent.parent / "gpt-tui.py"), run_name="__main__")