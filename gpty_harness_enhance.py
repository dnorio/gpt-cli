"""Patches do loop agente gpty: Herdr, @path, histórico."""
from __future__ import annotations

import asyncio
import os
import signal
import sys
import threading
from functools import wraps
from pathlib import Path

_APPLIED = False
_CFG = Path(__file__).resolve().parent


def apply() -> None:
    global _APPLIED
    if _APPLIED:
        return
    _APPLIED = True

    import gpty.workspace as ws
    from gpty.harness.app import HarnessApp
    from gpty.harness.chatgpt_model import ChatGPTModel
    from gpty.harness.state import save_state
    from gpty.rendering import clean
    from textual import events, work
    from textual.widgets import OptionList, Static, TextArea

    ws.COMPACT_WIDTH = int(os.environ.get("GPT_COMPACT_WIDTH", "100"))
    ws.NARROW_WIDTH = int(os.environ.get("GPT_NARROW_WIDTH", "52"))

    def _herdr(state: str, *, message: str | None = None) -> None:
        def _run() -> None:
            try:
                sys.path.insert(0, str(_CFG))
                from herdr_ipc import set_chatgpt_state

                set_chatgpt_state(state, message=message)
            except Exception:
                pass

        threading.Thread(target=_run, name="herdr-harness", daemon=True).start()

    _orig_watch_busy = HarnessApp.watch_busy

    @wraps(_orig_watch_busy)
    def watch_busy_herdr(self, busy: bool) -> None:
        _orig_watch_busy(self, busy)
        if busy:
            _herdr("working", message="ChatGPT…")
        else:
            _herdr("idle")

    HarnessApp.watch_busy = watch_busy_herdr  # type: ignore[method-assign]

    _orig_mount = HarnessApp.on_mount

    @wraps(_orig_mount)
    def on_mount_dn(self) -> None:
        _orig_mount(self)
        try:
            title = self.query_one("#workspace-title")
            if hasattr(title, "wording"):
                title.wording = "ChatGPT"
                title.retint()
        except Exception:
            pass
        root = Path(os.environ.get("GPT_WORKSPACE", str(Path.home() / "projects"))).expanduser()
        try:
            root_show = str(root).replace(str(Path.home()), "~")
        except Exception:
            root_show = str(root)
        self.notify(
            f"{root_show} · Ctrl+S envia · @arquivo · Ctrl+R histórico",
            timeout=8,
            severity="information",
        )

        def _boot() -> None:
            try:
                sys.path.insert(0, str(_CFG))
                from herdr_ipc import register_chatgpt

                register_chatgpt(state="idle")
            except Exception:
                pass

        threading.Thread(target=_boot, daemon=True).start()

        app = self

        def _sigint(_s: int, _f: object) -> None:
            try:
                app.call_from_thread(app.action_dn_sigint)
            except Exception:
                os._exit(130)

        try:
            signal.signal(signal.SIGINT, _sigint)
        except (ValueError, OSError, AttributeError):
            pass

    HarnessApp.on_mount = on_mount_dn  # type: ignore[method-assign]

    def action_dn_sigint(self) -> None:
        if self.busy:
            self.harness.cancel()
            self.busy = False
            self.notify("Cancelado.", timeout=3)
            _herdr("idle")
        else:
            _herdr("idle")
            self.exit()

    def action_dn_kill(self) -> None:
        if self.busy:
            self.harness.cancel()
        _herdr("idle")
        self.exit()

    HarnessApp.action_dn_sigint = action_dn_sigint  # type: ignore[attr-defined]
    HarnessApp.action_dn_kill = action_dn_kill  # type: ignore[attr-defined]

    HarnessApp.BINDINGS = [
        *HarnessApp.BINDINGS,
        ws.Binding("f9,ctrl+backslash", "dn_kill", "Sair", priority=True, show=False),
        ws.Binding("o", "history_read_only", "Só ler histórico", show=False),
    ]

    _orig_interrupt = HarnessApp.action_interrupt

    @wraps(_orig_interrupt)
    def interrupt_fast_cancel(self) -> None:
        if self.busy:
            self.harness.cancel()
            self.busy = False
            _herdr("idle")
            self.notify("Cancelado (Ctrl+C). De novo para sair.", timeout=4)
            return
        _orig_interrupt(self)

    HarnessApp.action_interrupt = interrupt_fast_cancel  # type: ignore[method-assign]

    _orig_submit = HarnessApp.action_submit

    @wraps(_orig_submit)
    async def submit_local(self) -> None:
        composer = self.query_one("#composer", TextArea)
        text = composer.text.rstrip()
        if not text:
            return await _orig_submit(self)
        try:
            sys.path.insert(0, str(_CFG))
            from gpt_local_context import expand_at_refs, try_slash_local

            handled, new_text, note = try_slash_local(text)
            if handled:
                if new_text is not None:
                    composer.text = new_text
                if note:
                    self.notify(
                        note,
                        timeout=6,
                        severity="warning" if new_text is None else "information",
                    )
                return
            if os.environ.get("GPT_LOCAL_OFF") != "1":
                expanded, inc = expand_at_refs(text)
                if expanded != text:
                    composer.text = expanded
                    if inc:
                        short = ", ".join(Path(p).name for p in inc[:4])
                        self.notify(f"Incluído: {short}", timeout=4)
        except Exception:
            pass
        await _orig_submit(self)

    HarnessApp.action_submit = submit_local  # type: ignore[method-assign]

    _orig_textarea_copy = TextArea.action_copy

    @wraps(_orig_textarea_copy)
    def copy_or_cancel(self) -> None:
        app = getattr(self, "app", None)
        if app is not None and getattr(app, "busy", False):
            app.harness.cancel()
            app.busy = False
            app.notify("Cancelado (Ctrl+C).", timeout=3)
            _herdr("idle")
            return
        return _orig_textarea_copy(self)

    TextArea.action_copy = copy_or_cancel  # type: ignore[method-assign]

    _orig_app_on_key = HarnessApp.on_key

    @wraps(_orig_app_on_key)
    async def on_key_dn(self, event: events.Key) -> None:
        if event.key in ("ctrl+c", "f9") and getattr(self, "busy", False):
            event.stop()
            event.prevent_default()
            if event.key == "f9":
                self.action_dn_kill()
            else:
                self.harness.cancel()
                self.busy = False
                _herdr("idle")
                self.notify("Cancelado.", timeout=3)
            return
        await _orig_app_on_key(self, event)

    HarnessApp.on_key = on_key_dn  # type: ignore[method-assign]

    # Histórico: Enter continua thread web (default gpty só abria leitura).
    HarnessApp.can_resume = True
    _read_archive_inner = ws.WorkspaceApp._read_archive.__wrapped__

    async def _dn_resume_conversation(self, conversation) -> None:
        if self.busy:
            self.notify("Cancela com Ctrl+C antes de retomar.", severity="warning", timeout=4)
            return
        self.busy = True
        try:
            self.query_one("#history-note", Static).update("Abrindo thread…")
        except Exception:
            pass
        backend = self.harness.model
        if not isinstance(backend, ChatGPTModel):
            self.busy = False
            self.notify("Sessão web indisponível.", severity="error")
            return
        client = backend.client
        try:
            await asyncio.to_thread(client.resume_conversation, conversation.id)
        except Exception as exc:
            self.busy = False
            self.notify(clean(str(exc)), severity="error", title="Não retomou")
            return

        backend.conversation_id = client.conversation_id
        msgs = getattr(client, "resumed_messages", None) or []
        backend.turns = max(1, (len(msgs) + 1) // 2)

        self.close_archive()
        self.harness.state.new_chat()
        if self.state_path is not None:
            save_state(self.harness.state, self.state_path)
        self._branch_changed()
        self.action_show_view("stream")
        if self._side == "history" and self.sidebar_open:
            self.action_toggle_history()
        self.action_show_side("message")

        scratch = _CFG / "scratch-conversation-id"
        try:
            scratch.write_text(str(conversation.id) + "\n")
            scratch.chmod(0o600)
        except OSError:
            pass

        self.busy = False
        title = clean(conversation.title)[:72]
        self.notify(f"{title}", timeout=6)
        self.composer.focus()

    HarnessApp._dn_resume_conversation = _dn_resume_conversation  # type: ignore[attr-defined]

    @work(exclusive=True, group="history-read")
    async def _read_archive_resume(self, conversation) -> None:
        if isinstance(self, HarnessApp) and not getattr(self, "_dn_history_read_only", False):
            await self._dn_resume_conversation(conversation)
            return
        self._dn_history_read_only = False
        await _read_archive_inner(self, conversation)

    ws.WorkspaceApp._read_archive = _read_archive_resume  # type: ignore[method-assign]

    @work(exclusive=True, group="history-read")
    async def action_resume_archived(self) -> None:  # type: ignore[misc]
        if self._archived is None:
            return
        await self._dn_resume_conversation(self._archived)

    HarnessApp.action_resume_archived = action_resume_archived  # type: ignore[method-assign]

    def action_history_read_only(self) -> None:
        index = self.query_one("#history-list", OptionList).highlighted
        if index is None or index >= len(self._history_shown):
            self.notify("Escolhe uma thread (↑↓).", timeout=3)
            return
        self._dn_history_read_only = True
        conv = self._history_shown[index]
        self._archived = conv
        self._read_archive(conv)

    HarnessApp.action_history_read_only = action_history_read_only  # type: ignore[attr-defined]

    _orig_filter_history = ws.WorkspaceApp._filter_history

    @wraps(_orig_filter_history)
    def _filter_history_pt(self) -> None:
        _orig_filter_history(self)
        if not isinstance(self, HarnessApp):
            return
        if self._history_shown:
            self.query_one("#history-note", Static).update(
                "↑↓ · Enter retoma · o leitura · Esc fecha"
            )

    ws.WorkspaceApp._filter_history = _filter_history_pt  # type: ignore[method-assign]