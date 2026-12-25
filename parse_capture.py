"""Monta creds.json gpty a partir de cURL ou headers copiados do DevTools."""
from __future__ import annotations

import re
import time

FIELD_MAP = {
    "oai-device-id": "device",
    "oai-session-id": "session",
    "oai-client-version": "version",
    "oai-client-build-number": "build",
    "oai-language": "lang",
    "oai-echo-logs": "echo",
    "oai-telemetry": "telemetry",
    "oai-genui-client-actions": "genui",
    "chatgpt-account-id": "account",
}

_CURL_FLAGS = re.compile(r"(-H|--header|-b|--cookie)\s+", re.IGNORECASE)


def _normalize_curl(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\\n", " ").replace("\\\r\n", " ")
    text = re.sub(r"\^\s*\n", " ", text)  # Windows cmd line continuations
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _read_quoted(s: str, i: int) -> tuple[str, int] | None:
    if i >= len(s):
        return None
    q = s[i]
    if q not in ("'", '"'):
        return None
    i += 1
    out: list[str] = []
    while i < len(s):
        c = s[i]
        if c == "\\" and q == '"' and i + 1 < len(s):
            out.append(s[i + 1])
            i += 2
            continue
        if c == q:
            return "".join(out), i + 1
        out.append(c)
        i += 1
    return None


def _read_bare_token(s: str, i: int) -> tuple[str, int]:
    start = i
    while i < len(s) and not s[i].isspace():
        i += 1
    return s[start:i], i


def _parse_curl_flags(text: str) -> dict[str, str]:
    """Extrai -H / -b do cURL (Chrome usa -b pro Cookie, não -H cookie)."""
    headers: dict[str, str] = {}
    cookie_b: str | None = None
    text = _normalize_curl(text)
    if not text.lower().startswith("curl"):
        return headers

    i = text.find(" ")
    if i < 0:
        return headers
    i += 1

    while i < len(text):
        if text[i].isspace():
            i += 1
            continue
        if text[i] == "-":
            m = _CURL_FLAGS.match(text, i)
            if not m:
                _, i = _read_bare_token(text, i)
                continue
            flag = m.group(1).lower()
            i = m.end()
            quoted = _read_quoted(text, i)
            if quoted:
                val, i = quoted
            else:
                val, i = _read_bare_token(text, i)
            if flag in ("-b", "--cookie"):
                cookie_b = val
            else:
                if ":" in val:
                    name, _, v = val.partition(":")
                    headers[name.strip().lower()] = v.strip()
            continue
        quoted = _read_quoted(text, i)
        if quoted:
            _, i = quoted
            continue
        _, i = _read_bare_token(text, i)

    if cookie_b and "cookie" not in headers:
        headers["cookie"] = cookie_b
    return headers


def _parse_raw_headers(block: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in block.replace("\r", "").splitlines():
        line = line.strip()
        if not line or line.startswith(":"):
            continue
        if ":" not in line:
            continue
        name, _, val = line.partition(":")
        if name.strip().startswith(":"):
            continue
        headers[name.strip().lower()] = val.strip()
    return headers


def _parse_powershell(text: str) -> dict[str, str]:
    headers: dict[str, str] = {}
    for m in re.finditer(
        r"['\"]?([A-Za-z0-9-]+)['\"]?\s*=\s*['\"]([^'\"]*)['\"]", text
    ):
        key, val = m.group(1).lower(), m.group(2)
        if key in ("authorization", "cookie") or key.startswith("openai-"):
            headers[key] = val
    return headers


def _missing_hint(headers: dict[str, str]) -> str:
    keys = sorted(headers.keys())
    preview = ", ".join(keys[:12]) + ("…" if len(keys) > 12 else "")
    missing = []
    if not headers.get("authorization"):
        missing.append("authorization")
    if not headers.get("cookie"):
        missing.append("cookie (-b no cURL)")
    base = f"Faltam: {', '.join(missing)}."
    if keys:
        base += f" Headers que o parser viu: {preview}."
    base += (
        " No Chrome: POST conversation → botão direito → Copiar → "
        "Copiar como cURL (bash). Precisa linha -H authorization e -b ou -H cookie."
    )
    return base


def headers_to_creds(headers: dict[str, str]) -> dict:
    auth = headers.get("authorization")
    cookie = headers.get("cookie")
    if not auth or not cookie:
        raise ValueError(_missing_hint(headers))
    creds: dict = {
        "issued_at": time.time(),
        "auth": auth,
        "cookie": cookie,
        "cookie_scope": "devtools-import",
        "headers": {},
    }
    chatreq = headers.get("openai-sentinel-chat-requirements-token")
    turnstile = headers.get("openai-sentinel-turnstile-token")
    proof = headers.get("openai-sentinel-proof-token")
    if chatreq and turnstile and proof:
        creds["chatreq"] = chatreq
        creds["turnstile"] = turnstile
        creds["proof"] = proof
    for hdr, field in FIELD_MAP.items():
        if hdr in headers:
            creds[field] = headers[hdr]
    for name in ("x-oai-is-pending-updates", "x-oai-is-client-observation"):
        if name in headers:
            creds["headers"][name] = headers[name]
    return creds


def import_capture(text: str) -> dict:
    text = text.strip()
    if not text:
        raise ValueError("Cole o cURL ou os headers do DevTools.")
    lower = text.lower()
    if lower.startswith("curl "):
        headers = _parse_curl_flags(text)
    elif "invoke-webrequest" in lower or "invoke-restmethod" in lower:
        headers = _parse_powershell(text)
    else:
        headers = _parse_raw_headers(text)
        if len(headers) < 2:
            headers = _parse_curl_flags("curl " + text)
    return headers_to_creds(headers)