"""Provider adapter for the existing in-process llama-cpp-python engine."""
from __future__ import annotations

import threading
from typing import Any

from ..llama_cpp_engine import LlamaCppEngine
from .base import ModelCapabilities, ProviderCapabilities, ProviderError, public_error


class LocalLlamaProvider:
    id = "llama.cpp"

    def __init__(self, engine: LlamaCppEngine):
        self.engine = engine
        self._cancel: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self.engine.loaded

    def chat(self, messages, *, temperature=None, max_tokens=2048) -> str:
        try:
            return self.engine.chat(messages, temperature=temperature, max_tokens=max_tokens)
        except Exception as exc:  # noqa: BLE001
            raise public_error(exc) from exc

    def stream(self, messages, *, request_id: str, cancelled=lambda: False,
               temperature=None, max_tokens=2048):
        local_cancel = threading.Event()
        request_id = str(request_id)
        with self._lock:
            if request_id in self._cancel:
                raise ProviderError("duplicate_request", "AI 请求标识重复", category="request")
            self._cancel[request_id] = local_cancel

        def stopped() -> bool:
            return local_cancel.is_set() or bool(cancelled())

        try:
            if stopped():
                return {"complete": False, "finishReason": "cancelled"}
            iterator = self.engine.stream_chat(
                messages, temperature=temperature, max_tokens=max_tokens, cancelled=stopped,
            )
            completion = yield from iterator
            return completion
        except Exception as exc:  # noqa: BLE001
            if stopped():
                return {"complete": False, "finishReason": "cancelled"}
            raise public_error(exc) from exc
        finally:
            with self._lock:
                self._cancel.pop(request_id, None)

    def complete(self, prompt: str, *, max_tokens=2048) -> str:
        return self.chat([{"role": "user", "content": str(prompt)}], max_tokens=max_tokens)

    def complete_with_tools(self, messages, *, tools, max_tokens=1024,
                            cancelled=lambda: False, request_id: str | None = None):
        if cancelled():
            raise ProviderError("cancelled", "AI 请求已取消", category="cancelled")
        try:
            result = self.engine.complete_with_tools(messages, tools=tools, max_tokens=max_tokens)
        except Exception as exc:  # noqa: BLE001
            if cancelled():
                raise ProviderError("cancelled", "AI 请求已取消", category="cancelled") from exc
            raise public_error(exc) from exc
        if cancelled():
            raise ProviderError("cancelled", "AI 请求已取消", category="cancelled")
        return result

    def cancel(self, request_id: str) -> bool:
        with self._lock:
            event = self._cancel.get(str(request_id))
        if event is None:
            return False
        event.set()
        return True

    def health(self) -> dict[str, Any]:
        path = self.engine.model_path
        return {
            "ok": bool(path and path.is_file()),
            "state": "loaded" if self.loaded else "ready" if path and path.is_file() else "unconfigured",
        }

    def list_models(self) -> list[dict[str, Any]]:
        if not self.engine.model_path:
            return []
        return [{"id": self.engine.model_path.name, "local": True, "available": self.engine.model_path.is_file()}]

    def capabilities(self) -> dict[str, Any]:
        provider = ProviderCapabilities(tool_calling=True).public_dict()
        model_id = self.engine.model_path.name if self.engine.model_path else "unconfigured"
        model = ModelCapabilities(
            model_id=model_id,
            # GGUF chat templates vary. The adapter can attempt tools, but the
            # selected model remains unknown until llama.cpp accepts a call.
            tool_calling=None,
            context_window=self.engine.n_ctx,
        ).public_dict()
        return {"provider": provider, "model": model}

    def shutdown(self) -> None:
        with self._lock:
            events = tuple(self._cancel.values())
        for event in events:
            event.set()
        self.engine.shutdown()


def build_local_provider(config: dict[str, Any]) -> LocalLlamaProvider:
    model_path = str(config.get("model_path") or "").strip() or None
    engine = LlamaCppEngine(
        model_path=model_path,
        n_ctx=config.get("n_ctx", 8192),
        temperature=config.get("temperature", 0.3),
        n_threads=config.get("n_threads"),
        n_gpu_layers=config.get("n_gpu_layers", -1),
    )
    return LocalLlamaProvider(engine)
