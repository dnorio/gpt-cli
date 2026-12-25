"""Patches no TUI gpty: tempo, cores, cópia, atalhos."""
from __future__ import annotations

import asyncio
import os
import shutil
import signal
import sys
import subprocess
import threading
import time
import uuid
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory

_APPLIED = False
_HELP = Path(__file__).with_name("GPT-TUI.md")


def apply() -> None:
    global _APPLIED
    if _APPLIED:
        return
    _APPLIED = True

    import gpty.workspace as ws
    from gpty.chat_tui import ChatApp, COMMANDS
    from gpty import transcript
    from textual import events, work
    from textual.widgets import Button, TextArea

    # < COMPACT_WIDTH = sidebar drawer / “phone”; 100 é o default gpty (72 forçava cedo demais).
    ws.COMPACT_WIDTH = int(os.environ.get("GPT_COMPACT_WIDTH", "100"))
    ws.NARROW_WIDTH = int(os.environ.get("GPT_NARROW_WIDTH", "52"))

    # /help em PT
    import gpty.chat_tui as ct

    ct.COMMANDS = (
        "/new · conversa nova\n"
        "/resume ID · abrir thread\n"
        "/model · modelo e thinking\n"
        "/images · galeria de imagens\n"
        "/quit · sair\n"
        "? · atalhos (tecla)\n"
        "F8 · print Windows (Win+Shift+S → cola img)\n"
        "@arquivo · inclui arquivo/pasta no envio (workspace)\n"
        "/cat /ls /run /pwd · máquina local (não envia)\n"
        "/local · ajuda arquivos locais\n"
        "Clique mensagem · ↑↓ · c copia · duplo-clique copia · drag seleciona"
    )

    _orig_entry = transcript.message_entry

    def message_entry_with_time(message: dict):
        entry = _orig_entry(message)
        if not entry:
            return None
        ct = message.get("create_time")
        if isinstance(ct, (int, float)) and not isinstance(ct, bool):
            stamp = datetime.fromtimestamp(ct, tz=UTC).astimezone().strftime("%d/%m %H:%M:%S")
            entry = dict(entry)
            entry["label"] = f"{entry['label']} · {stamp}"
        return entry

    transcript.message_entry = message_entry_with_time  # type: ignore[assignment]

    _orig_write = ChatApp._write_message

    @wraps(_orig_write)
    def write_message_ts(self, label: str, text: str, color: str, *, stream: bool = False):
        if " · " not in label:
            label = f"{label}  ·  {datetime.now().astimezone():%d/%m %H:%M:%S}"
        return _orig_write(self, label, text, color, stream=stream)

    ChatApp._write_message = write_message_ts  # type: ignore[method-assign]

    extra = """
#masthead {
    background: $g-raised;
    color: $g-gold;
}
#event-log {
    scrollbar-color: $g-accent;
    scrollbar-background: $g-raised;
}
#composer-wrap {
    border: solid $g-line;
    padding: 0 1 1 1;
}
#composer {
    border: none;
    min-height: 3;
    padding: 0 1;
}
#composer:focus {
    border: none;
}
#status {
    color: $g-muted;
}
TranscriptLog.-can-focus:focus {
    border: tall $g-accent;
}
#sidebar {
    border-left: tall $g-line;
}
#workspace-title {
    text-style: bold;
}
#composer-title {
    color: $g-accent;
}
"""
    ChatApp.CSS = ChatApp.CSS + extra

    _orig_resize_composer = ws.WorkspaceApp._resize_composer

    @wraps(_orig_resize_composer)
    def resize_composer_min(self) -> None:
        _orig_resize_composer(self)
        try:
            h = self.composer.styles.height
            if h is not None and int(h) < 3:
                self.composer.styles.height = 3
        except (TypeError, ValueError):
            pass

    ws.WorkspaceApp._resize_composer = resize_composer_min  # type: ignore[method-assign]

    _orig_copy_msg = ws.TranscriptLog.action_copy_message

    @wraps(_orig_copy_msg)
    def copy_message_pt(self) -> None:
        _orig_copy_msg(self)
        if self.message is not None:
            self.app.notify("Mensagem copiada.", timeout=2)

    ws.TranscriptLog.action_copy_message = copy_message_pt  # type: ignore[method-assign]

    _orig_click = ws.TranscriptLog.on_click

    @wraps(_orig_click)
    def on_click_double_copy(self, event) -> None:
        now = time.monotonic()
        last = getattr(self, "_dn_last_click", 0.0)
        self._dn_last_click = now
        _orig_click(self, event)
        if now - last < 0.4 and self.message is not None:
            self.action_copy_message()

    ws.TranscriptLog.on_click = on_click_double_copy  # type: ignore[method-assign]

    def action_show_shortcuts(self) -> None:
        body = _HELP.read_text(encoding="utf-8") if _HELP.is_file() else COMMANDS
        lines = [ln for ln in body.splitlines() if ln.strip()][:28]
        self.notify("\n".join(lines), title="Atalhos", timeout=12)

    ChatApp.action_show_shortcuts = action_show_shortcuts  # type: ignore[attr-defined]
    async def action_paste_winshot(self) -> None:
        if not self.composer.has_focus or self.composer.read_only:
            return
        shots = Path(
            os.environ.get("GPT_SCREENSHOTS", str(Path.home() / "projects/.screenshots"))
        ).expanduser()
        latest = shots / "latest.png"
        gs = Path.home() / "bin" / "grok-shot"
        if gs.is_file():
            try:
                await asyncio.to_thread(
                    subprocess.run,
                    [str(gs), "-q"],
                    capture_output=True,
                    timeout=25,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        if not latest.is_file():
            self.notify(
                "Sem print: Win+Shift+S no Windows, depois F8 (ou rode gs no shell).",
                severity="warning",
                timeout=6,
            )
            return
        if self._clipboard_dir is None:
            self._clipboard_dir = TemporaryDirectory(prefix="gpty-paste-")
        dest = Path(self._clipboard_dir.name) / f"winshot-{uuid.uuid4().hex[:10]}.png"
        try:
            await asyncio.to_thread(shutil.copy2, latest, dest)
        except OSError:
            self.notify("Não consegui copiar o PNG.", severity="error")
            return
        self._insert_paste(f"[!!{dest}]", image=True)
        self.notify("Print anexado no rascunho — Enter envia.", timeout=3)

    ChatApp.action_paste_winshot = action_paste_winshot  # type: ignore[attr-defined]
    ChatApp.BINDINGS = [
        *ChatApp.BINDINGS,
        ws.Binding("question_mark,slash shift+question_mark", "show_shortcuts", "Atalhos", priority=True),
        ws.Binding("f8,ctrl+shift+v", "paste_winshot", "Print", priority=True, show=False),
        ws.Binding("f9,ctrl+backslash", "dn_kill_tui", "Sair forçado", priority=True, show=False),
        ws.Binding("ctrl+shift+c", "dn_cancel_send", "Cancelar envio", priority=True, show=False),
    ]

    _orig_marked = ws.WorkspaceApp.copy_marked

    @wraps(_orig_marked)
    def copy_marked_pt(self) -> bool:
        ok = _orig_marked(self)
        if ok:
            self.notify("Seleção copiada.", timeout=2)
        return ok

    ws.WorkspaceApp.copy_marked = copy_marked_pt  # type: ignore[method-assign]

    def _herdr_state_bg(state: str, *, message: str | None = None) -> None:
        def _run() -> None:
            try:
                sys.path.insert(0, str(Path(__file__).parent))
                from herdr_ipc import set_chatgpt_state

                set_chatgpt_state(state, message=message)
            except Exception:
                pass

        threading.Thread(target=_run, name="herdr-state", daemon=True).start()

    _orig_mount = ChatApp.on_mount

    @wraps(_orig_mount)
    def on_mount_help(self) -> None:
        _orig_mount(self)
        try:
            title = self.query_one("#workspace-title")
            if hasattr(title, "wording"):
                title.wording = "ChatGPT"
                title.retint()
        except Exception:
            pass
        try:
            w = shutil.get_terminal_size().columns
            if w >= 110:
                self._sidebar_override = False
                self._set_sidebar_visibility()
        except Exception:
            pass
        try:
            w = shutil.get_terminal_size().columns
        except OSError:
            w = 0
        layout_hint = ""
        if w and w < 120:
            layout_hint = "Largura baixa — `gpt layout`. "
        self.notify(
            f"{layout_hint}F8 print · ? atalhos · Ctrl+C cancela · Ctrl+Q sai",
            timeout=11,
            severity="information",
        )
        def _boot_herdr() -> None:
            try:
                sys.path.insert(0, str(Path(__file__).parent))
                from herdr_ipc import register_chatgpt

                register_chatgpt(state="idle")
            except Exception:
                pass

        threading.Thread(target=_boot_herdr, name="gpt-herdr-boot", daemon=True).start()

        app = self

        def _sigint(_signum: int, _frame: object) -> None:
            try:
                app.call_from_thread(app.action_dn_sigint)
            except Exception:
                os._exit(130)

        try:
            signal.signal(signal.SIGINT, _sigint)
        except (ValueError, OSError, AttributeError):
            pass

        def tick() -> None:
            try:
                _watch_busy_stuck(self)
            finally:
                self.set_timer(12.0, tick, name="dn-busy-watch")

        self.set_timer(12.0, tick, name="dn-busy-watch")

    def _watch_busy_stuck(self) -> None:
        if not getattr(self, "_busy", False):
            return
        since = float(getattr(self, "_dn_busy_since", 0.0) or 0.0)
        if since <= 0:
            return
        age = time.monotonic() - since
        limit = float(os.environ.get("GPT_STUCK_BUSY_SEC", "75"))
        if age < limit:
            return
        last = float(getattr(self, "_dn_last_stream", since))
        if time.monotonic() - last < 45:
            return
        ChatApp._dn_force_reset_busy(self, status="Demorou demais — reset")
        self.notify("Travou; sincronizei credenciais. Tente de novo.", severity="warning", timeout=8)
        _spawn_gpt_sync()
        setattr(self, "_dn_busy_since", 0.0)

    _send_inner = ChatApp._send.__wrapped__
    _orig_submit = ChatApp._submit
    _CFG = Path(__file__).resolve().parent
    _CREDS = Path(
        os.environ.get("CHATGPT_CREDENTIALS", str(Path.home() / ".chatgpt" / "creds.json"))
    ).expanduser()

    def _spawn_gpt_sync(*, quiet: bool = True) -> None:
        py = sys.executable
        sync = _CFG / "gpt-sync-cdp.py"
        if not sync.is_file():
            return

        def _run() -> None:
            try:
                subprocess.run(
                    [py, str(sync), "--no-reload", "--wait", "20"],
                    capture_output=True,
                    timeout=120,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired):
                pass

        threading.Thread(target=_run, name="gpt-sync-bg", daemon=True).start()

    def _force_reset_busy(self, *, status: str = "Cancelado · draft mantido") -> None:
        try:
            self.workers.cancel_all()
        except Exception:
            pass
        try:
            self.end_stream()
        except Exception:
            pass
        self._pending = None
        try:
            self.query_one("#event-log", ws.TranscriptLog).stop_printing()
        except Exception:
            pass
        self._busy = False
        self._refresh_status(status)
        _herdr_state_bg("idle")

    def _dn_is_waiting(self) -> bool:
        if getattr(self, "_busy", False):
            return True
        try:
            label = str(self.query_one("#run-button", Button).label)
            if "WAIT" in label.upper():
                return True
        except Exception:
            pass
        return bool(getattr(self, "sending", False))

    def _dn_cancel_wait(self, *, msg: str = "Envio cancelado.", kill: bool = False) -> None:
        _force_reset_busy(self)
        self.notify(msg, timeout=4)
        if kill:
            _herdr_state_bg("idle")
            self.exit()

    ChatApp._dn_force_reset_busy = _force_reset_busy  # type: ignore[attr-defined]
    ChatApp._dn_is_waiting = _dn_is_waiting  # type: ignore[attr-defined]
    ChatApp._dn_cancel_wait = _dn_cancel_wait  # type: ignore[attr-defined]

    def action_dn_cancel_send(self) -> None:
        if _dn_is_waiting(self):
            _dn_cancel_wait(self)
            return
        self.notify("Nada aguardando.", timeout=2)

    def action_dn_kill_tui(self) -> None:
        _dn_cancel_wait(self, msg="Saindo (F9).", kill=True)

    def action_dn_sigint(self) -> None:
        if _dn_is_waiting(self):
            _dn_cancel_wait(self, msg="SIGINT: cancelado.")
        else:
            _herdr_state_bg("idle")
            self.exit()

    ChatApp.action_dn_cancel_send = action_dn_cancel_send  # type: ignore[attr-defined]
    ChatApp.action_dn_kill_tui = action_dn_kill_tui  # type: ignore[attr-defined]
    ChatApp.action_dn_sigint = action_dn_sigint  # type: ignore[attr-defined]

    _orig_textarea_copy = TextArea.action_copy

    @wraps(_orig_textarea_copy)
    def textarea_copy_or_cancel(self) -> None:
        app = getattr(self, "app", None)
        if app is not None and _dn_is_waiting(app):
            app._dn_cancel_wait()
            return
        return _orig_textarea_copy(self)

    TextArea.action_copy = textarea_copy_or_cancel  # type: ignore[method-assign]

    _orig_app_on_key = ChatApp.on_key

    @wraps(_orig_app_on_key)
    async def on_key_cancel_busy(self, event: events.Key) -> None:
        if event.key in ("ctrl+c", "ctrl+backslash", "f9") and _dn_is_waiting(self):
            event.stop()
            event.prevent_default()
            if event.key == "f9":
                self.action_dn_kill_tui()
            else:
                self.action_dn_cancel_send()
            return
        await _orig_app_on_key(self, event)

    ChatApp.on_key = on_key_cancel_busy  # type: ignore[method-assign]

    @wraps(_orig_submit)
    def submit_herdr(self) -> None:
        if self._busy and self.composer.text.rstrip():
            self.notify("Aguardando resposta… Ctrl+C cancela.", severity="warning", timeout=4)
            return
        was_busy = self._busy
        text = self.composer.text.rstrip()
        try:
            sys.path.insert(0, str(_CFG))
            from gpt_local_context import expand_at_refs, try_slash_local

            handled, new_text, note = try_slash_local(text)
            if handled:
                if new_text is not None:
                    self.composer.text = new_text
                    self.composer.focus()
                if note:
                    self.notify(
                        note,
                        timeout=6,
                        severity="warning" if new_text is None else "information",
                    )
                return
        except Exception:
            pass
        name = (text.split(maxsplit=1)[0] if text else "").lower()
        will_send = bool(
            text or self.documents
        ) and name not in {
            "/new",
            "/resume",
            "/model",
            "/thinking",
            "/images",
            "/tokens",
            "/auto",
            "/quit",
            "/help",
        }
        if will_send and not was_busy:
            try:
                from gpt_tokens import bundle_fresh, load_creds

                if not bundle_fresh(load_creds(_CREDS)):
                    _spawn_gpt_sync()
                    self.notify(
                        "Sessão velha — sincronizando. Tente enviar de novo em instantes.",
                        severity="warning",
                        timeout=6,
                    )
            except Exception:
                pass
        if will_send and not was_busy and os.environ.get("GPT_LOCAL_OFF") != "1":
            try:
                from gpt_local_context import expand_at_refs

                expanded, included = expand_at_refs(self.composer.text.rstrip())
                if expanded != self.composer.text.rstrip():
                    self.composer.text = expanded
                    if included:
                        short = ", ".join(Path(p).name for p in included[:4])
                        self.notify(f"Incluído: {short}", timeout=4)
            except Exception:
                pass
        _orig_submit(self)
        if will_send and not was_busy and self._busy:
            _herdr_state_bg("working", message="ChatGPT…")
            setattr(self, "_dn_busy_since", time.monotonic())

    ChatApp._submit = submit_herdr  # type: ignore[method-assign]

    @work(name="chatgpt_send", exclusive=True)
    @wraps(_send_inner)
    async def send_save_scratch(self, text: str, documents: tuple) -> None:
        try:
            await asyncio.wait_for(
                _send_inner(self, text, documents),
                timeout=float(os.environ.get("GPT_SEND_TIMEOUT", "240")),
            )
        except asyncio.TimeoutError:
            _force_reset_busy(self, status="Sem resposta")
            self.notify("Demorou demais. Sincronizei a sessão; tente de novo ou /new.", severity="error", timeout=10)
            _spawn_gpt_sync()
            return
        except asyncio.CancelledError:
            _force_reset_busy(self)
            raise
        finally:
            _herdr_state_bg("idle")
        cid = getattr(self.client, "conversation_id", None)
        if cid:
            scratch = Path(__file__).parent / "scratch-conversation-id"
            try:
                scratch.write_text(str(cid) + "\n")
                scratch.chmod(0o600)
            except OSError:
                pass

    ChatApp._send = send_save_scratch  # type: ignore[method-assign]

    _orig_receive = ChatApp.receive_text

    @wraps(_orig_receive)
    def receive_track(self, text: str) -> None:
        setattr(self, "_dn_last_stream", time.monotonic())
        return _orig_receive(self, text)

    ChatApp.receive_text = receive_track  # type: ignore[method-assign]

    _orig_refresh = ChatApp._refresh_status

    @wraps(_orig_refresh)
    def refresh_status_dn(self, message: str = "") -> None:
        _orig_refresh(self, message)
        # gpty trava composer em _busy — mata UX; envio ainda bloqueado em _submit.
        try:
            self.composer.read_only = False
        except Exception:
            pass

    ChatApp._refresh_status = refresh_status_dn  # type: ignore[method-assign]

    _orig_quit = ChatApp.action_quit

    _orig_interrupt = ChatApp.action_interrupt

    @wraps(_orig_interrupt)
    def interrupt_reset(self) -> None:
        if _dn_is_waiting(self):
            _dn_cancel_wait(self, msg="Envio cancelado (Ctrl+C).")
            return
        _orig_interrupt(self)

    ChatApp.action_interrupt = interrupt_reset  # type: ignore[method-assign]

    @wraps(_orig_quit)
    def quit_busy_escape(self) -> None:
        if _dn_is_waiting(self):
            _dn_cancel_wait(self, msg="Cancelado. Ctrl+Q de novo sai sem envio.")
            return
        _herdr_state_bg("idle")
        self.exit()

    ChatApp.action_quit = quit_busy_escape  # type: ignore[method-assign]

    ChatApp.on_mount = on_mount_help  # type: ignore[method-assign]

    _orig_command = ChatApp._command

    @wraps(_orig_command)
    def command_herdr(self, name: str, argument: str) -> None:
        try:
            _orig_command(self, name, argument)
        finally:
            if not self._busy:
                _herdr_state_bg("idle")

    ChatApp._command = command_herdr  # type: ignore[method-assign]