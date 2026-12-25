#!/usr/bin/env python3
"""gpty.main with gpty_enhance (do not edit site-packages)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gpty_enhance

gpty_enhance.apply()

from gpty.main import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())