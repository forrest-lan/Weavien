"""OpenAI-compatible HTTP provider backed by a Weavien-owned llama-server.

The provider starts the configured executable lazily. Request cancellation
closes only the matching client connection; whether that stops native
generation is server-build-specific and must be verified before advertising
hard cancellation.
"""
from __future__ import annotations

import http.client
import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

from .base import ModelCapabilities, ProviderCapabilities, ProviderError
from .local_runtime import OwnedProcess


class LocalServerProvider:
    id = "llama-server"

    def __init__(self, config: dict[str, Any]):
        self.model_path = Path(str(config.get("model_path") or "")).expanduser().resolve()
        self.executable = Path(str(config.get("llama_server_path") or "")).expanduser().resolve()
        self.n_ctx = int(config.get("n_ctx", 8192))
        self.n_gpu_layers = int(config.get("n_gpu_layers", 0))
        self.n_threads = config.get("n_threads")
        self.startup_timeout = max(2.0, float(config.get("runtime_startup_timeout", 90)))
        self.request_timeout = max(5.0, float(config.get("runtime_request_timeout", 600)))
        self.log_path = config.get("runtime_log_path")
        self._lock = threading.RLock()
        self._active: dict[str, http.client.HTTPConnection] = {}
        self._port: int | None = None
        self._process = OwnedProcess(self.executable, log_path=self.log_path)
        self._state = "stopped"
        self._closed = False

    @property
    def loaded(self) -> bool:
        return self._state == "ready" and self._process.snapshot().returncode is None

    def _reserve_port(self) -> int:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("127.0.0.1", 0))
            return int(sock.getsockname()[1])
        finally:
            sock.close()

    @property
    def _base_url(self) -> str:
        if self._port is None:
            raise ProviderError("runtime_not_ready", "本地 AI 服务尚未启动")
        return f"http://127.0.0.1:{self._port}"

    def _start(self) -> None:
        with self._lock:
            if self._closed:
                raise ProviderError("provider_shutdown", "本地 AI Provider 已关闭")
            if self.loaded:
                return
            if not self.model_path.is_file():
                raise ProviderError("model_not_found", "AI 模型文件不存在或不可访问", category="configuration")
            if not self.executable.is_file():
                raise ProviderError("runtime_missing", "本地 AI 运行程序不存在", category="configuration")
            self._state = "starting"
            self._port = self._reserve_port()
            args = [
                "--model", str(self.model_path),
                "--host", "127.0.0.1",
                "--port", str(self._port),
                "--ctx-size", str(self.n_ctx),
                "--n-gpu-layers", str(self.n_gpu_layers),
            ]
            if self.n_threads:
                args.extend(["--threads", str(int(self.n_threads))])
            try:
                self._process.start(args, cwd=self.executable.parent)
                deadline = time.monotonic() + self.startup_timeout
                last_error = None
                while time.monotonic() < deadline:
                    snap = self._process.snapshot()
                    if snap.returncode is not None:
                        raise ProviderError("runtime_exited", "本地 AI 服务启动后意外退出", retryable=True)
                    try:
                        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=1.5)
                        conn.request("GET", "/health")
                        response = conn.getresponse()
                        response.read()
                        conn.close()
                        if response.status == 200:
                            self._process.mark_ready()
                            self._state = "ready"
                            return
                        last_error = f"HTTP {response.status}"
                    except (OSError, http.client.HTTPException) as exc:
                        last_error = type(exc).__name__
                    time.sleep(0.25)
                raise ProviderError("runtime_start_timeout", "本地 AI 服务启动超时", retryable=True)
            except Exception:
                self._state = "failed"
                self._process.stop()
                raise

    def _connection(self, request_id: str | None = None) -> http.client.HTTPConnection:
        self._start()
        conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=self.request_timeout)
        if request_id:
            key = str(request_id)
            with self._lock:
                if key in self._active:
                    raise ProviderError("duplicate_request", "AI 请求标识重复", category="request")
                self._active[key] = conn
        return conn

    @staticmethod
    def _payload(messages, *, temperature, max_tokens, stream=False, tools=None):
        payload = {
            "messages": messages,
            "temperature": 0.3 if temperature is None else float(temperature),
            "max_tokens": int(max_tokens),
            "stream": bool(stream),
        }
        if tools is not None:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return payload

    def chat(self, messages, *, temperature=None, max_tokens=2048) -> str:
        result = self._post_json("/v1/chat/completions", self._payload(
            messages, temperature=temperature, max_tokens=max_tokens,
        ))
        choices = result.get("choices") or []
        if not choices:
            return ""
        message = choices[0].get("message") or {}
        return str(message.get("content") or "")

    def _post_json(self, path: str, payload: dict, request_id: str | None = None):
        conn = self._connection(request_id)
        try:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            conn.request("POST", path, body=body, headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            raw = response.read()
            if response.status < 200 or response.status >= 300:
                raise ProviderError("runtime_request_failed", "本地 AI 服务拒绝了请求", retryable=response.status >= 500)
            try:
                return json.loads(raw.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise ProviderError("runtime_invalid_response", "本地 AI 服务返回了无法识别的数据") from exc
        except ProviderError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            raise ProviderError("runtime_connection_failed", "无法连接本地 AI 服务", retryable=True) from exc
        finally:
            conn.close()
            if request_id:
                with self._lock:
                    self._active.pop(str(request_id), None)

    def stream(self, messages, *, request_id: str, cancelled=lambda: False,
               temperature=None, max_tokens=2048):
        request_id = str(request_id)
        conn = self._connection(request_id)
        try:
            body = json.dumps(self._payload(
                messages, temperature=temperature, max_tokens=max_tokens, stream=True,
            ), ensure_ascii=False).encode("utf-8")
            conn.request("POST", "/v1/chat/completions", body=body,
                         headers={"Content-Type": "application/json", "Accept": "text/event-stream"})
            response = conn.getresponse()
            if response.status < 200 or response.status >= 300:
                response.read()
                raise ProviderError("runtime_request_failed", "本地 AI 服务拒绝了请求", retryable=response.status >= 500)
            buffer = b""
            while True:
                if cancelled():
                    return {"complete": False, "finishReason": "cancelled"}
                chunk = response.read1(4096) if hasattr(response, "read1") else response.read(4096)
                if not chunk:
                    break
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.strip()
                    if not line or not line.startswith(b"data:"):
                        continue
                    data = line[5:].strip()
                    if data == b"[DONE]":
                        return {"complete": True, "finishReason": "stop"}
                    try:
                        event = json.loads(data.decode("utf-8"))
                    except (UnicodeError, json.JSONDecodeError):
                        continue
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta") or {}
                    content = delta.get("content")
                    if content:
                        yield str(content)
                    if choice.get("finish_reason") is not None:
                        return {"complete": choice.get("finish_reason") == "stop",
                                "finishReason": choice.get("finish_reason")}
            return {"complete": False, "finishReason": "connection_closed"}
        except ProviderError:
            raise
        except (OSError, http.client.HTTPException) as exc:
            if cancelled():
                return {"complete": False, "finishReason": "cancelled"}
            raise ProviderError("runtime_stream_failed", "本地 AI 流式连接中断", retryable=True) from exc
        finally:
            conn.close()
            with self._lock:
                self._active.pop(request_id, None)

    def complete(self, prompt: str, *, max_tokens=2048) -> str:
        return self.chat([{"role": "user", "content": str(prompt)}], max_tokens=max_tokens)

    def complete_with_tools(self, messages, *, tools, max_tokens=1024,
                            cancelled=lambda: False, request_id: str | None = None):
        if cancelled():
            raise ProviderError("cancelled", "AI 请求已取消", category="cancelled")
        result = self._post_json("/v1/chat/completions", self._payload(
            messages, temperature=None, max_tokens=max_tokens, tools=tools,
        ), request_id=request_id)
        if cancelled():
            raise ProviderError("cancelled", "AI 请求已取消", category="cancelled")
        choices = result.get("choices") or []
        return choices[0].get("message", {}) if choices else {}

    def cancel(self, request_id: str) -> bool:
        with self._lock:
            conn = self._active.get(str(request_id))
        if conn is None:
            return False
        try:
            conn.close()
        except OSError:
            pass
        # Disconnect is best-effort only. The pinned server build must be
        # tested to establish whether native generation actually stops.
        return True

    def health(self) -> dict[str, Any]:
        if not self.loaded:
            return {"ok": False, "state": self._state}
        try:
            conn = http.client.HTTPConnection("127.0.0.1", self._port, timeout=1.5)
            conn.request("GET", "/health")
            response = conn.getresponse()
            response.read()
            conn.close()
            return {"ok": response.status == 200, "state": self._state}
        except OSError:
            return {"ok": False, "state": "unhealthy"}

    def list_models(self) -> list[dict[str, Any]]:
        if not self.loaded:
            return []
        try:
            data = self._get_json("/v1/models")
            return [{"id": item.get("id", self.model_path.name), "local": True, "available": True}
                    for item in data.get("data", [])]
        except ProviderError:
            return []

    def _get_json(self, path):
        conn = self._connection()
        try:
            conn.request("GET", path)
            response = conn.getresponse()
            raw = response.read()
            if response.status != 200:
                raise ProviderError("runtime_request_failed", "本地 AI 服务请求失败")
            return json.loads(raw.decode("utf-8"))
        finally:
            conn.close()

    def capabilities(self) -> dict[str, Any]:
        return {
            "provider": ProviderCapabilities(
                tool_calling=True, cancellation="connection_abort_unverified",
            ).public_dict(),
            "model": ModelCapabilities(
                model_id=self.model_path.name if self.model_path else "unconfigured",
                tool_calling=None, context_window=self.n_ctx,
            ).public_dict(),
        }

    def unload(self) -> None:
        """Stop the owned server and release its model; next request reloads lazily."""
        with self._lock:
            if self._active:
                raise ProviderError("runtime_busy", "仍有 AI 请求运行，暂不能卸载", retryable=True)
            self._state = "stopping"
            self._process.stop()
            self._port = None
            self._state = "stopped"

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
            connections = tuple(self._active.values())
            self._active.clear()
            self._state = "stopping"
            for conn in connections:
                try:
                    conn.close()
                except OSError:
                    pass
            self._process.stop()
            self._port = None
            self._state = "stopped"


def build_local_server_provider(config: dict[str, Any]) -> LocalServerProvider:
    return LocalServerProvider(config)
