from __future__ import annotations

from pathlib import Path
import threading
from typing import Any
from .reasoning_filter import ReasoningFilter


class LlamaCppEngine:
    """Lazy in-process llama.cpp engine.

    The model is deliberately loaded on first request so editor startup is not
    coupled to model availability or llama-cpp-python installation.
    """

    def __init__(self, model_path=None, n_ctx=8192, temperature=0.3, n_threads=None, n_gpu_layers=-1):
        self.model_path = Path(model_path) if model_path else None
        self.n_ctx = int(n_ctx)
        self.temperature = float(temperature)
        self.n_threads = n_threads
        self.n_gpu_layers = int(n_gpu_layers)
        self.llm = None
        self.lock = threading.RLock()

    @property
    def loaded(self) -> bool:
        return self.llm is not None

    def load(self):
        with self.lock:
            if self.llm is not None:
                return self.llm
            if not self.model_path or not self.model_path.exists():
                raise FileNotFoundError(f"AI model not found: {self.model_path}")
            try:
                from llama_cpp import Llama
            except ImportError as exc:
                raise RuntimeError(
                    "llama-cpp-python is not installed. Install it in the desktop Python environment first."
                ) from exc

            kwargs: dict[str, Any] = {
                "model_path": str(self.model_path),
                "n_ctx": self.n_ctx,
                "n_gpu_layers": self.n_gpu_layers,
                "verbose": False,
            }
            if self.n_threads:
                kwargs["n_threads"] = int(self.n_threads)
            self.llm = Llama(**kwargs)
            return self.llm

    def chat(self, messages, *, temperature=None, max_tokens=2048) -> str:
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")
        llm = self.load()
        with self.lock:
            result = llm.create_chat_completion(
                messages=messages,
                temperature=self.temperature if temperature is None else float(temperature),
                max_tokens=int(max_tokens),
            )
        choices = result.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        reasoning = ReasoningFilter()
        return reasoning.feed(str(message.get("content") or "")) + reasoning.finish()
    def complete_with_tools(self, messages, *, tools, max_tokens=1024):
        """One native llama.cpp function-call turn, without implicit fallback.

        GGUF chat templates differ: unsupported tool-calling models must fail
        explicitly rather than pretend a tool ran or silently edit the Source.
        """
        if not isinstance(messages, list) or not messages:
            raise ValueError('messages must be a non-empty list')
        llm = self.load()
        with self.lock:
            try:
                return llm.create_chat_completion(
                    messages=messages, tools=tools, tool_choice='auto',
                    temperature=self.temperature, max_tokens=int(max_tokens),
                )
            except (TypeError, ValueError) as exc:
                raise RuntimeError('local_model_tool_calling_unsupported') from exc

    def stream_chat(self, messages, *, temperature=None, max_tokens=2048, cancelled=lambda: False):
        """Yield text deltas from llama.cpp chat completion."""
        if not isinstance(messages, list) or not messages:
            raise ValueError("messages must be a non-empty list")
        llm = self.load()
        # Keep one generation at a time: llama.cpp model instances are not
        # safely re-entrant, but yielding lets the UI receive tokens live.
        with self.lock:
            if cancelled():
                return {"complete": False, "finishReason": "cancelled"}
            stream = llm.create_chat_completion(
                messages=messages,
                temperature=self.temperature if temperature is None else float(temperature),
                max_tokens=int(max_tokens),
                stream=True,
            )
            finish_reason = None
            reasoning = ReasoningFilter()
            try:
                for chunk in stream:
                    if cancelled():
                        return {"complete": False, "finishReason": "cancelled"}
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    if choices[0].get("finish_reason") is not None:
                        finish_reason = choices[0]["finish_reason"]
                    delta = choices[0].get("delta") or {}
                    text = delta.get("content")
                    if text:
                        visible = reasoning.feed(str(text))
                        if visible:
                            yield visible
            finally:
                if hasattr(stream, "close"):
                    stream.close()
            if cancelled():
                return {"complete": False, "finishReason": "cancelled"}
            tail = reasoning.finish()
            if tail:
                yield tail
            return {"complete": finish_reason == "stop", "finishReason": finish_reason}

    def shutdown(self) -> None:
        """Release the in-process model after active generation leaves the lock."""
        with self.lock:
            llm, self.llm = self.llm, None
            if llm is not None and hasattr(llm, "close"):
                llm.close()

