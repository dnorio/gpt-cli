#!/usr/bin/env python3
"""Sincroniza ~/.chatgpt/creds.json a partir do Chrome com CDP (:9222)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

_CFG = Path(__file__).resolve().parent
sys.path.insert(0, str(_CFG))
from parse_capture import headers_to_creds  # noqa: E402

CDP_HOST = "127.0.0.1"
CDP_PORT = 9222
BACKEND_RE = re.compile(r"https://chatgpt\.com/backend-api/")
FINALIZE_PATH = "sentinel/chat-requirements/finalize"
CONV_PREPARE = "f/conversation/prepare"
CONV_SEND = "f/conversation"


def _http_json(url: str) -> object:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return json.loads(resp.read().decode())


def _pick_chatgpt_target(targets: list) -> dict:
    for t in targets:
        url = t.get("url") or ""
        if "chatgpt.com" in url and t.get("type") == "page":
            return t
    for t in targets:
        if (t.get("url") or "").startswith("https://chatgpt.com"):
            return t
    raise SystemExit(
        "Nenhuma aba chatgpt.com no Chrome. Abre o ChatGPT logado e roda de novo."
    )


def _hdr_lower(headers: dict | list | None) -> dict[str, str]:
    if not headers:
        return {}
    if isinstance(headers, dict):
        return {str(k).lower(): str(v) for k, v in headers.items()}
    out: dict[str, str] = {}
    for item in headers:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("key")
        val = item.get("value")
        if name and val is not None:
            out[str(name).lower()] = str(val)
    return out


def _cookies_header(associated: list | None) -> str:
    if not associated:
        return ""
    parts: list[str] = []
    for c in associated:
        if not isinstance(c, dict):
            continue
        name = c.get("name")
        val = c.get("value")
        if name and val is not None:
            parts.append(f"{name}={val}")
    return "; ".join(parts)


def _merge_request_headers(sent: dict, extra: dict | None) -> dict[str, str]:
    req = sent.get("request") or {}
    headers = _hdr_lower(req.get("headers"))
    if extra:
        for k, v in _hdr_lower(extra.get("headers")).items():
            headers.setdefault(k, v)
        cookie = _cookies_header(extra.get("associatedCookies"))
        if cookie and not headers.get("cookie"):
            headers["cookie"] = cookie
    return headers


class CdpSession:
    pending: dict[str, dict]
    finished: set[str]

    def __init__(self, ws_url: str):
        import websocket  # type: ignore

        self.pending = {}
        self.finished = set()
        self._ws = websocket.create_connection(ws_url, timeout=120)
        self._id = 0

    def close(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass

    def call(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        mid = self._id
        payload = {"id": mid, "method": method}
        if params:
            payload["params"] = params
        self._ws.send(json.dumps(payload))
        while True:
            raw = self._ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result") or {}
            self._on_event(msg)

    def drain(self, seconds: float) -> None:
        deadline = time.time() + seconds
        self._ws.settimeout(0.5)
        while time.time() < deadline:
            try:
                raw = self._ws.recv()
            except Exception:
                continue
            self._on_event(json.loads(raw))

    def _on_event(self, msg: dict) -> None:
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "Network.requestWillBeSent":
            self._on_request_will_be_sent(params)
        elif method == "Network.requestWillBeSentExtraInfo":
            self._on_extra_info(params)
        elif method == "Network.responseReceived":
            self._on_response_received(params)
        elif method == "Network.loadingFinished":
            self._on_loading_finished(params)

    def _on_request_will_be_sent(self, params: dict) -> None:
        req = params.get("request") or {}
        url = req.get("url") or ""
        if not BACKEND_RE.search(url):
            return
        rid = params.get("requestId")
        if not rid:
            return
        self.pending[rid] = {"url": url, "sent": params, "extra": None}

    def _on_extra_info(self, params: dict) -> None:
        rid = params.get("requestId")
        if not rid or rid not in self.pending:
            return
        self.pending[rid]["extra"] = params

    def _on_response_received(self, params: dict) -> None:
        rid = params.get("requestId")
        if not rid or rid not in self.pending:
            return
        self.pending[rid]["response"] = params.get("response") or {}

    def _on_loading_finished(self, params: dict) -> None:
        rid = params.get("requestId")
        if rid:
            self.finished.add(rid)


def _apply_sentinel_from_finalize(session: CdpSession, creds: dict) -> bool:
    for rid, meta in session.pending.items():
        url = meta.get("url") or ""
        if FINALIZE_PATH not in url or rid not in session.finished:
            continue
        try:
            post_raw = session.call(
                "Network.getRequestPostData", {"requestId": rid}
            ).get("postData")
        except RuntimeError:
            post_raw = None
        if post_raw:
            try:
                post = json.loads(post_raw)
            except json.JSONDecodeError:
                post = {}
            for src, dst in (("turnstile", "turnstile"), ("proofofwork", "proof")):
                val = post.get(src)
                if isinstance(val, str) and val.strip():
                    creds[dst] = val.strip()
        try:
            body = session.call(
                "Network.getResponseBody", {"requestId": rid}
            ).get("body")
        except RuntimeError:
            continue
        if not body:
            continue
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            continue
        chatreq = data.get("token") or data.get("chat_requirements_token")
        if isinstance(chatreq, str) and chatreq.strip():
            creds["chatreq"] = chatreq.strip()
        if data.get("expire_at") is not None:
            creds["expires_at"] = data["expire_at"]
        return bool(creds.get("chatreq") and creds.get("turnstile") and creds.get("proof"))
    return False


def _cdp_focus_composer(session: CdpSession) -> bool:
    result = session.call(
        "Runtime.evaluate",
        {
            "expression": """(() => {
              const sels = [
                '#prompt-textarea',
                '[data-testid="composer-text-input"]',
                'motion-content-by-key-kbd-PromptTextarea',
                'div.ProseMirror'
              ];
              for (const sel of sels) {
                const el = document.querySelector(sel);
                if (el) { el.focus(); return true; }
              }
              const any = document.querySelector('[contenteditable="true"]');
              if (any) { any.focus(); return true; }
              return false;
            })()""",
            "returnByValue": True,
        },
    )
    return bool((result.get("result") or {}).get("value"))


def _cdp_press_enter(session: CdpSession) -> None:
    for typ in ("keyDown", "keyUp"):
        session.call(
            "Input.dispatchKeyEvent",
            {
                "type": typ,
                "key": "Enter",
                "code": "Enter",
                "windowsVirtualKeyCode": 13,
                "nativeVirtualKeyCode": 13,
            },
        )


def _auto_send_probe(session: CdpSession, *, wait_s: float = 50.0) -> bool:
    """Envia '.' num chat novo via CDP; captura bundle no POST f/conversation."""
    session.call("Page.enable")
    session.call("Runtime.enable")
    try:
        session.call("Input.enable")
    except RuntimeError:
        pass
    session.call("Page.navigate", {"url": "https://chatgpt.com/"})
    focused = False
    deadline = time.time() + 22.0
    while time.time() < deadline:
        session.drain(0.45)
        if _cdp_focus_composer(session):
            focused = True
            time.sleep(0.6)
            break
    if not focused:
        return False
    session.call("Input.insertText", {"text": "."})
    time.sleep(0.25)
    _cdp_press_enter(session)
    end = time.time() + wait_s
    while time.time() < end:
        session.drain(0.4)
        for rid, meta in session.pending.items():
            url = meta.get("url") or ""
            req = (meta.get("sent") or {}).get("request") or {}
            if CONV_SEND not in url or req.get("method") != "POST":
                continue
            headers = _merge_request_headers(meta.get("sent") or {}, meta.get("extra"))
            if headers.get("openai-sentinel-chat-requirements-token"):
                return True
    return False


def _bundle_from_pending(session: CdpSession, creds: dict) -> bool:
    for rid, meta in session.pending.items():
        url = meta.get("url") or ""
        req = (meta.get("sent") or {}).get("request") or {}
        if CONV_SEND not in url or req.get("method") != "POST":
            continue
        headers = _merge_request_headers(meta.get("sent") or {}, meta.get("extra"))
        for key in (
            "openai-sentinel-chat-requirements-token",
            "openai-sentinel-turnstile-token",
            "openai-sentinel-proof-token",
        ):
            if headers.get(key):
                field = {
                    "openai-sentinel-chat-requirements-token": "chatreq",
                    "openai-sentinel-turnstile-token": "turnstile",
                    "openai-sentinel-proof-token": "proof",
                }[key]
                creds[field] = headers[key]
    if not (
        creds.get("chatreq") and creds.get("turnstile") and creds.get("proof")
    ):
        _apply_sentinel_from_finalize(session, creds)
    return bool(creds.get("chatreq") and creds.get("turnstile") and creds.get("proof"))


def capture_from_chrome(
    *,
    reload: bool = True,
    wait_s: float = 25.0,
    sniff_send: bool = False,
    auto_send: bool = False,
) -> dict:
    version_url = f"http://{CDP_HOST}:{CDP_PORT}/json/version"
    try:
        _http_json(version_url)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise SystemExit(
            f"Chrome CDP off ({CDP_HOST}:{CDP_PORT}). Sobe Chrome com --remote-debugging-port=9222."
        ) from exc

    targets = _http_json(f"http://{CDP_HOST}:{CDP_PORT}/json/list")
    if not isinstance(targets, list):
        raise SystemExit("Resposta estranha do CDP /json/list")
    target = _pick_chatgpt_target(targets)
    ws_url = target.get("webSocketDebuggerUrl")
    if not ws_url:
        raise SystemExit("Aba ChatGPT sem webSocketDebuggerUrl")

    session = CdpSession(ws_url)
    try:
        session.call("Network.enable", {"maxPostDataSize": 5_000_000})
        session.call("Page.enable")
        if reload:
            session.call("Page.reload", {"ignoreCache": True})
        elif sniff_send:
            print(
                "Sniff: manda UMA mensagem curta no ChatGPT (Enter na aba)…",
                file=sys.stderr,
            )

        deadline = time.time() + wait_s
        saw_send = False
        while time.time() < deadline:
            session.drain(0.4)
            auth_ready = False
            bundle_ok = False
            for rid, meta in session.pending.items():
                url = meta.get("url") or ""
                headers = _merge_request_headers(
                    meta.get("sent") or {}, meta.get("extra")
                )
                if headers.get("authorization") and headers.get("cookie"):
                    auth_ready = True
                if sniff_send and CONV_SEND in url and (meta.get("sent") or {}).get(
                    "request", {}
                ).get("method") == "POST":
                    saw_send = True
                    if headers.get("openai-sentinel-chat-requirements-token"):
                        bundle_ok = True
                if FINALIZE_PATH in url and rid in session.finished:
                    bundle_ok = True
            if sniff_send and saw_send and auth_ready and bundle_ok:
                break
            if not sniff_send and auth_ready and bundle_ok:
                break
            if auth_ready and not reload and not sniff_send and time.time() > deadline - 5:
                break

        best_headers: dict[str, str] | None = None
        for meta in session.pending.values():
            headers = _merge_request_headers(meta.get("sent") or {}, meta.get("extra"))
            if not headers.get("authorization"):
                continue
            if not headers.get("cookie"):
                continue
            best_headers = headers
            if "conversations" in (meta.get("url") or ""):
                break

        if not best_headers:
            raise SystemExit(
                "Não achei authorization+cookie no tráfego. "
                "Recarrega chatgpt.com manualmente ou roda: gpt-sync --reload"
            )

        creds = headers_to_creds(best_headers)

        # Sentinel do POST de envio (bundle fresco, não consumido pelo reload da página)
        for rid, meta in session.pending.items():
            url = meta.get("url") or ""
            req = (meta.get("sent") or {}).get("request") or {}
            if CONV_SEND not in url or req.get("method") != "POST":
                continue
            headers = _merge_request_headers(meta.get("sent") or {}, meta.get("extra"))
            for key in (
                "openai-sentinel-chat-requirements-token",
                "openai-sentinel-turnstile-token",
                "openai-sentinel-proof-token",
            ):
                if headers.get(key):
                    field = {
                        "openai-sentinel-chat-requirements-token": "chatreq",
                        "openai-sentinel-turnstile-token": "turnstile",
                        "openai-sentinel-proof-token": "proof",
                    }[key]
                    creds[field] = headers[key]
            if creds.get("chatreq") and creds.get("turnstile") and creds.get("proof"):
                break

        if not (
            creds.get("chatreq") and creds.get("turnstile") and creds.get("proof")
        ):
            _apply_sentinel_from_finalize(session, creds)

        if auto_send and not (
            creds.get("chatreq") and creds.get("turnstile") and creds.get("proof")
        ):
            print("Auto: probe '.' no chatgpt.com (CDP)…", file=sys.stderr)
            if _auto_send_probe(session):
                _bundle_from_pending(session, creds)

        for rid, meta in session.pending.items():
            url = meta.get("url") or ""
            if FINALIZE_PATH not in url and CONV_PREPARE not in url:
                continue
            headers = _merge_request_headers(meta.get("sent") or {}, meta.get("extra"))
            for key in (
                "openai-sentinel-chat-requirements-token",
                "openai-sentinel-turnstile-token",
                "openai-sentinel-proof-token",
            ):
                if headers.get(key):
                    field = {
                        "openai-sentinel-chat-requirements-token": "chatreq",
                        "openai-sentinel-turnstile-token": "turnstile",
                        "openai-sentinel-proof-token": "proof",
                    }[key]
                    creds.setdefault(field, headers[key])

        creds["cookie_scope"] = "chrome-cdp-sync"
        creds["issued_at"] = time.time()
        return creds
    finally:
        session.close()


def save_creds(creds: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(creds, indent=2) + "\n")
    tmp.chmod(0o600)
    tmp.replace(path)
    path.chmod(0o600)
    try:
        from gpt_tokens import write_sidecar

        write_sidecar(path)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-reload",
        action="store_true",
        help="Não recarrega a aba",
    )
    parser.add_argument(
        "--sniff-send",
        action="store_true",
        help="Espera você enviar UMA msg no ChatGPT (bundle fresco p/ gpt-go)",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=None,
        help="Segundos escutando rede (default 25 ou 60 com --sniff-send)",
    )
    parser.add_argument(
        "--credentials",
        default=None,
        help="Destino (default CHATGPT_CREDENTIALS)",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Auth + bundle automático (CDP; pode enviar '.' num chat novo)",
    )
    args = parser.parse_args()
    if args.auto:
        args.no_reload = False
        args.sniff_send = False
    cred_path = Path(
        args.credentials
        or __import__("os").environ.get(
            "CHATGPT_CREDENTIALS", str(Path.home() / ".chatgpt" / "creds.json")
        )
    ).expanduser()

    wait_s = args.wait
    if wait_s is None:
        if args.auto:
            wait_s = 30.0
        else:
            wait_s = 60.0 if args.sniff_send else 25.0
    creds = capture_from_chrome(
        reload=not args.no_reload and not args.sniff_send,
        wait_s=wait_s,
        sniff_send=args.sniff_send,
        auto_send=bool(args.auto),
    )
    missing_sentinel = not (
        creds.get("chatreq") and creds.get("turnstile") and creds.get("proof")
    )
    save_creds(creds, cred_path)
    print(f"OK: {cred_path}")
    if missing_sentinel:
        print(
            "Aviso: bundle sentinel incompleto — gpt send pode rodar challenge lento.",
            file=sys.stderr,
        )
        print(
            "No ChatGPT, manda uma mensagem curta e roda: gpt-sync --no-reload",
            file=sys.stderr,
        )
    else:
        print("Bundle sentinel OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())