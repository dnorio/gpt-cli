#!/usr/bin/env python3
"""Local machine context in web chat (light harness): @path, /cat, /ls, /run."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

MAX_INLINE_BYTES = int(os.environ.get("GPT_LOCAL_MAX_BYTES", "48000"))
RUN_TIMEOUT = float(os.environ.get("GPT_LOCAL_RUN_TIMEOUT", "45"))
MAX_RUN_CHARS = int(os.environ.get("GPT_LOCAL_RUN_CHARS", "16000"))

# @~/foo  @./bar  @rel/baz  (does not match @http)
AT_REF = re.compile(r"(?<![\w/@])@((?:~|\.{1,2})?[/\w.@+-]+)")

_LANG = {
    ".py": "python",
    ".rs": "rust",
    ".js": "javascript",
    ".ts": "typescript",
    ".json": "json",
    ".md": "markdown",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".sh": "bash",
    ".toml": "toml",
    ".html": "html",
    ".css": "css",
}


def workspace_root() -> Path:
    raw = os.environ.get("GPT_WORKSPACE", str(Path.home() / "projects"))
    root = Path(raw).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_in_workspace(raw: str, *, root: Path | None = None) -> Path:
    root = root or workspace_root()
    raw = raw.strip().strip('"').strip("'")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = (root / p).resolve()
    else:
        p = p.resolve()
    try:
        p.relative_to(root)
    except ValueError as exc:
        raise PermissionError(f"fora do workspace ({root}): {raw}") from exc
    return p


def _lang(suffix: str) -> str:
    return _LANG.get(suffix.lower(), "")


def _read_text(path: Path, *, max_bytes: int = MAX_INLINE_BYTES) -> str:
    data = path.read_bytes()
    if len(data) > max_bytes:
        head = data[:max_bytes].decode("utf-8", errors="replace")
        return f"{head}\n… [{len(data):,} bytes total, truncado em {max_bytes:,}]"
    return data.decode("utf-8", errors="replace")


def _list_dir(path: Path, *, limit: int = 200) -> str:
    lines: list[str] = []
    try:
        entries = sorted(path.iterdir(), key=lambda c: (not c.is_dir(), c.name.lower()))
    except OSError as exc:
        return f"error: {exc}"
    for child in entries[:limit]:
        mark = "d" if child.is_dir() else "f"
        lines.append(f"{mark} {child.name}")
    if len(entries) > limit:
        lines.append(f"… +{len(entries) - limit} entradas")
    return "\n".join(lines)


def fence_path(path: Path, body: str) -> str:
    lang = _lang(path.suffix)
    return f"\n\n```{lang}\n# {path}\n{body.rstrip()}\n```\n"


def expand_at_refs(text: str, *, root: Path | None = None) -> tuple[str, list[str]]:
    """Replace @paths with code blocks before sending to ChatGPT."""
    root = root or workspace_root()
    included: list[str] = []

    def repl(match: re.Match[str]) -> str:
        raw = match.group(1)
        if raw.startswith("http://") or raw.startswith("https://"):
            return match.group(0)
        try:
            path = resolve_in_workspace(raw, root=root)
        except (OSError, PermissionError, ValueError) as exc:
            return f"{match.group(0)} `[local: {exc}]`"
        if path.is_dir():
            included.append(str(path))
            return fence_path(path, _list_dir(path))
        if not path.is_file():
            return f"{match.group(0)} `[local: missing]`"
        included.append(str(path))
        return fence_path(path, _read_text(path))

    expanded = AT_REF.sub(repl, text)
    return expanded, included


def _run_shell(command: str, *, root: Path) -> str:
    command = command.strip()
    if not command:
        return "empty command"
    try:
        proc = subprocess.run(
            ["bash", "-c", command],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT,
            env={**os.environ, "NO_COLOR": "1"},
        )
    except subprocess.TimeoutExpired:
        return f"timeout after {RUN_TIMEOUT:g}s"
    out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
    out = out.strip() or "(no output)"
    if len(out) > MAX_RUN_CHARS:
        out = out[:MAX_RUN_CHARS] + f"\n… [truncated at {MAX_RUN_CHARS} chars]"
    return f"exit {proc.returncode}\n{out}"


def try_slash_local(line: str) -> tuple[bool, str | None, str]:
    """
    Local commands that do NOT go to ChatGPT — inject into the composer.

    Returns: (handled, new_composer_text | None, notify_message)
    """
    text = line.strip()
    if not text.startswith("/"):
        return False, None, ""

    parts = text.split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    root = workspace_root()

    if cmd in ("/local", "/machine", "/help-local"):
        body = (
            f"workspace: {root}\n"
            "@caminho no texto → inclui arquivo/pasta no envio\n"
            "/cat PATH · /ls [PATH] · /run CMD · /pwd · /ws\n"
            "gpt harness → loop com tools (read/list/shell)"
        )
        return True, body, "Local help"

    if cmd == "/pwd":
        body = f"cwd: {Path.cwd()}\nworkspace: {root}"
        return True, body, "pwd"

    if cmd == "/ws":
        return True, str(root), "workspace"

    if cmd == "/ls":
        rel = arg or "."
        try:
            path = resolve_in_workspace(rel, root=root)
            if not path.is_dir():
                return True, None, f"not a directory: {rel}"
            body = fence_path(path, _list_dir(path))
            return True, body.strip(), f"ls {path}"
        except (OSError, PermissionError) as exc:
            return True, None, str(exc)

    if cmd == "/cat":
        if not arg:
            return True, None, "uso: /cat PATH"
        try:
            path = resolve_in_workspace(arg, root=root)
            if path.is_dir():
                body = fence_path(path, _list_dir(path))
            elif path.is_file():
                body = fence_path(path, _read_text(path))
            else:
                return True, None, f"no such file: {arg}"
            return True, body.strip(), f"cat {path.name}"
        except (OSError, PermissionError) as exc:
            return True, None, str(exc)

    if cmd == "/run":
        if not arg:
            return True, None, "uso: /run comando shell"
        out = _run_shell(arg, root=root)
        body = f"```bash\n# $ {arg}\n{out}\n```"
        return True, body, "run ok"

    if cmd == "/inc":
        if not arg:
            return True, None, "uso: /inc PATH (cola no composer)"
        try:
            path = resolve_in_workspace(arg, root=root)
            if path.is_dir():
                body = fence_path(path, _list_dir(path))
            else:
                body = fence_path(path, _read_text(path))
            return True, body.strip(), f"inc {path.name}"
        except (OSError, PermissionError) as exc:
            return True, None, str(exc)

    return False, None, ""