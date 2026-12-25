"""No secrets in the repository."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_NAMES = frozenset(
    {
        "creds.json",
        "tokens.json",
        ".env",
        ".auth-server-token",
        "scratch-conversation-id",
    }
)

SENSITIVE_SNIPPETS = [
    re.compile(r'"chatreq"\s*:\s*"[A-Za-z0-9_-]{20,}"'),
    re.compile(r'"proof"\s*:\s*"[A-Za-z0-9_./+-]{30,}"'),
    re.compile(r"Bearer\s+ey[A-Za-z0-9_-]{20,}"),
]


def _tracked_files() -> list[Path]:
    p = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    )
    return [ROOT / line for line in p.stdout.splitlines() if line.strip()]


def test_no_forbidden_filenames_tracked() -> None:
    hits = [f for f in _tracked_files() if f.name in FORBIDDEN_NAMES]
    assert not hits, hits


def test_no_sensitive_patterns_in_tracked_text() -> None:
    for path in _tracked_files():
        if path.suffix in {".png", ".jpg", ".pyc"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat in SENSITIVE_SNIPPETS:
            assert not pat.search(text), f"sensitive pattern in {path.relative_to(ROOT)}"