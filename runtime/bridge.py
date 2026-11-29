from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Any

from services.ai import AIContext, attach_references, build_context
from services.ai.providers import public_error
from .daily_templates import DailyTemplateService
from .host import HostRuntime
from .search import FolderSearchService
from .services.daily import DailyBridgeMixin
from .services.events import EventQueueMixin
from .services.files import FileWorkspaceMixin
from .services.host import HostServicesMixin
from .services.file_sync import RuntimeFileSyncMixin
from .services.ofes import OFESMixin

logger = logging.getLogger(__name__)


class RuntimeBridge(
    EventQueueMixin,
    OFESMixin,
    DailyBridgeMixin,
    FileWorkspaceMixin,
    HostServicesMixin,
    RuntimeFileSyncMixin,
):
    """Framework-neutral facade used by a thin GUI js_api adapter.

    The bridge may own threads/event queues, but it never owns GUI Window
    objects or document Source.  This keeps pywebview replaceable and prevents
    native object graphs from being reflected into JavaScript.
    """

    def __init__(self, host: HostRuntime) -> None:
        self.host = host
        self._folder_search = FolderSearchService()
        self._daily_templates = DailyTemplateService(Path(__file__).resolve().parents[1], getattr(host, "root", Path(__file__).resolve().parents[1]))
        self._pending: list[dict[str, Any]] = []
        self._pending_lock = threading.Lock()
        self._ai_cancel: dict[str, threading.Event] = {}
        self._ai_lock = threading.Lock()
        self._agent_plugins = None
        self._agent_verify = None
        self._rag = None
        self._template_editor_window = None
        self._ofes = None
        self._capability_gateway = None
        self._ofes_tasks: dict[str, dict[str, Any]] = {}
        self._ofes_tasks_lock = threading.RLock()
        self._documents = None
        self._external_sync = None
        for name in ("settings:changed", "command:invoke", "file:recentChanged", "file:workspaceChanged", "ai:stream", "ai:templatesChanged", "daily:templatesChanged", "daily:templateApplied", "daily:templateEditRequested", "daily:planEditRequested", "ofes:event"):
            host.events.on(name, self._queue_for(name))

    @staticmethod
    def _safe(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001
            # Runtime capability failures are reported as data, but the real
            # cause must still reach the log rather than only the GUI status bar.
            logger.exception("runtime capability failed: %s", getattr(fn, "__qualname__", fn))
            return {"ok": False, "error": str(exc)}

    # AI ----------------------------------------------------------------
    def ai_status(self):
        return self._safe(self.host.ai.status)

    def ai_config_snapshot(self):
        return self._safe(self.host.ai.config_snapshot)

    def ai_config_update(self, values):
        with self._ai_lock:
            busy = bool(self._ai_cancel)
        if busy:
            return {"ok": False, "error": "AI is generating; stop the current request before changing model settings"}
        return self._safe(self.host.ai.update_config, values)

    def ai_test_connection(self, values=None):
        with self._ai_lock:
            if self._ai_cancel:
                return {'ok': False, 'error': '请先停止当前模型任务'}
        return self._safe(self.host.ai.test_connection, values)

    def ai_choose_model(self):
        path = self.host.files.choose_open_path((
            "GGUF model (*.gguf)",
            "All files (*.*)",
        ))
        if not path:
            return {"ok": True, "cancelled": True}
        return {"ok": True, "path": path}

    @staticmethod
    def _ai_context(value):
        if not isinstance(value, dict):
            return None
        return build_context(
            selection=value.get("selection", ""),
            nearby=value.get("nearby", ""),
            document=value.get("document", ""),
        )

    def set_template_editor_window(self, window):
        self._template_editor_window = window

    def open_template_editor(self, seed=None):
        if self._template_editor_window is None:
            return {"ok": False, "unavailable": True, "error": "独立模板窗口需要桌面宿主"}
        return self._safe(self._template_editor_window.open, seed or {"action": "manage"})

    def ai_template_list(self):
        return self._safe(self.host.ai.template_list)

    def ai_template_save(self, data):
        result = self._safe(self.host.ai.template_save, data)
        if result.get("ok"):
            self.host.events.emit("ai:templatesChanged", {})
        return result

    def ai_template_delete(self, template_id: str):
        result = self._safe(self.host.ai.template_delete, template_id)
        if result.get("ok"):
            self.host.events.emit("ai:templatesChanged", {})
        return result

    def bind_readonly_agent(self, plugins, verifier):
        """Trusted composition root binds product tools and a revision verifier."""
        self._agent_plugins = plugins
        self._agent_verify = verifier

    def bind_rag(self, rag):
        """Bind the product-owned note/reference retrieval facade."""
        self._rag = rag

    def _retrieve_for_task(self, task, ctx):
        if self._rag is None or not isinstance(task, dict):
            return []
        raw = task.get('retrieval')
        if not isinstance(raw, dict):
            return []
        mode = str(raw.get('mode') or 'off').strip().lower()
        if mode == 'off' or not getattr(self._rag, 'available', False):
            return []
        try:
            limit = max(1, min(int(raw.get('limit', 6)), 12))
        except (TypeError, ValueError):
            limit = 6
        query_parts = [
            str(task.get('prompt') or '').strip(),
            str(task.get('instruction') or '').strip(),
            str(task.get('document_title') or '').strip(),
            str((ctx.selection if ctx else '') or '')[:800],
            str((ctx.nearby if ctx else '') or '')[-800:],
            str((ctx.document if ctx else '') or '')[:600],
        ]
        query = "\n".join(part for part in query_parts if part)
        if not query.strip():
            return []
        try:
            return self._rag.retrieve(
                mode, query[:2400], limit=limit,
                exclude_document_id=task.get('documentId'),
            )
        except Exception:  # Retrieval failure must not break the AI stream.
            logger.exception("RAG retrieval failed")
            return []

    def _start_readonly_agent(self, task):
        from services.ai.agent_runner import AgentRunner
        import asyncio
        if self._agent_plugins is None or self._agent_verify is None:
            return {'ok': False, 'error': 'agent_unavailable'}
        document_id = task.get('documentId')
        revision = task.get('sourceRevision')
        prompt = task.get('prompt')
        retrieval = task.get('retrieval') or {}
        retrieval_mode = str(retrieval.get('mode') or 'mixed').lower() if isinstance(retrieval, dict) else 'mixed'
        try:
            if document_id is not None and (not isinstance(document_id, str) or type(revision) is not int):
                raise ValueError('document_binding_required')
            if document_id is not None:
                self._agent_verify(document_id, revision)
            if not isinstance(prompt, str) or not prompt.strip():
                raise ValueError('agent_prompt_required')
        except (ValueError, KeyError) as exc:
            return {'ok': False, 'error': str(exc)}

        def generate(request_id, cancelled):
            runner = AgentRunner(self.host.ai, self._agent_plugins, self._agent_verify)
            result = asyncio.run(runner.run(prompt, document_id=document_id,
                                            revision=revision, retrieval_mode=retrieval_mode,
                                            cancelled=cancelled.is_set, request_id=request_id))
            if result.get('text'):
                yield result['text']
            return {'complete': True, 'finishReason': 'stop',
                    'citations': result.get('citations', [])}

        return self._start_ai_stream(generate,
            {'scope': 'document', 'resultMode': 'reference',
             'documentTruncated': False, 'contextComplete': True},
            cancellable_factory=True)

    def _start_ai_stream(self, iterator_factory, response_meta=None, *, cancellable_factory=False):
        request_id = uuid.uuid4().hex
        cancelled = threading.Event()
        with self._ai_lock:
            self._ai_cancel[request_id] = cancelled

        def worker():
            full: list[str] = []
            terminal_sent = False

            def terminal(payload):
                nonlocal terminal_sent
                if terminal_sent:
                    return
                terminal_sent = True
                self.host.events.emit("ai:stream", {"id": request_id, **payload})

            def stop_if_cancelled() -> bool:
                if not cancelled.is_set():
                    return False
                terminal({"type": "cancelled"})
                return True

            try:
                self.host.events.emit("ai:stream", {"id": request_id, "type": "started"})
                iterator = iter(iterator_factory(request_id, cancelled) if cancellable_factory else iterator_factory())
                completion = None
                while True:
                    if stop_if_cancelled():
                        return
                    try:
                        delta = next(iterator)
                    except StopIteration as end:
                        completion = end.value
                        break
                    if stop_if_cancelled():
                        return
                    full.append(str(delta))
                    self.host.events.emit("ai:stream", {"id": request_id, "type": "delta", "text": str(delta)})
                if stop_if_cancelled():
                    return
                completion = completion if isinstance(completion, dict) else {}
                terminal({"type": "done", "text": "".join(full),
                          "complete": completion.get("complete") is True,
                          "finishReason": completion.get("finishReason"),
                          "citations": completion.get("citations") or []})
            except Exception as exc:  # noqa: BLE001
                if cancelled.is_set():
                    terminal({"type": "cancelled"})
                else:
                    logger.exception("AI stream failed: %s", request_id)
                    error = public_error(exc)
                    terminal({"type": "error", "error": str(error), "errorCode": error.code,
                              "errorType": error.category, "retryable": error.retryable})
            finally:
                try:
                    if "iterator" in locals() and hasattr(iterator, "close"):
                        iterator.close()
                finally:
                    with self._ai_lock:
                        self._ai_cancel.pop(request_id, None)

        threading.Thread(target=worker, name=f"weavien-ai-{request_id[:8]}", daemon=True).start()
        result = {"ok": True, "id": request_id}
        if isinstance(response_meta, dict):
            result.update(response_meta)
        return result

    def _start_no_evidence(self, scope, ctx):
        def stream():
            yield "未在指定知识库中找到可靠依据。请调整检索关键词、补充知识源或关闭知识库检索后再试。"
            return {"complete": True, "finishReason": "stop", "citations": []}
        return self._start_ai_stream(stream, {
            "scope": scope, "resultMode": "reference", "references": [],
            "documentTruncated": bool(ctx.document_truncated),
            "contextComplete": not bool(ctx.document_truncated or ctx.nearby_truncated),
        })

    def ai_stream_task(self, task, context=None):
        if isinstance(task, dict) and task.get('kind') == 'agent':
            return self._start_readonly_agent(task)
        # Scope resolution is a Runtime verdict, so a rejected task must come back
        # as data the shell can display instead of a transport-level exception.
        try:
            ctx = self._ai_context(context) or AIContext()
            references = self._retrieve_for_task(task, ctx)
            raw_retrieval = task.get('retrieval') if isinstance(task, dict) else None
            requested_mode = str((raw_retrieval or {}).get('mode') or 'off').strip().lower() if isinstance(raw_retrieval, dict) else 'off'
            ctx = attach_references(ctx, references, requested=requested_mode not in ('', 'off'))
            scope = self.host.ai.resolve_task_scope(task, ctx)
            result_mode = self.host.ai.resolve_task_result_mode(task)
            if result_mode == "reference" and requested_mode in ("knowledge", "mixed") and not references:
                return self._start_no_evidence(scope, ctx)
        except Exception as exc:  # noqa: BLE001
            logger.exception("AI task rejected: %s", task)
            return {"ok": False, "error": str(exc)}
        return self._start_ai_stream(
            lambda request_id, cancelled: self.host.ai.stream_task(
                task, context=ctx, request_id=request_id, cancelled=cancelled.is_set,
            ),
            {"scope": scope, "resultMode": result_mode, "references": references,
             "documentTruncated": bool(ctx and ctx.document_truncated),
             "contextComplete": not bool(ctx and (ctx.document_truncated or ctx.nearby_truncated or ctx.references_truncated))},
            cancellable_factory=True,
        )

    def ai_cancel(self, request_id: str):
        with self._ai_lock:
            event = self._ai_cancel.get(str(request_id))
        if event is None:
            return False
        event.set()
        ai = getattr(self.host, "ai", None)
        if ai is not None and hasattr(ai, "cancel"):
            ai.cancel(str(request_id))
        return True
