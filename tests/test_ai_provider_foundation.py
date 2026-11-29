import asyncio
import json
from pathlib import Path
import threading

import pytest

from services.ai.agent_runner import AgentRunner
from services.ai.model_service import AIService
from services.ai.providers import LocalLlamaProvider, ProviderError, ProviderRegistry
from services.ai.templates import PromptTemplateManager
from runtime.bridge import RuntimeBridge


class FakeEngine:
    def __init__(self):
        self.loaded = False
        self.model_path = None
        self.n_ctx = 4096
        self.closed = False

    def chat(self, messages, **kwargs):
        return "ok"

    def stream_chat(self, messages, *, cancelled, **kwargs):
        yield "first"
        if cancelled():
            return {"complete": False, "finishReason": "cancelled"}
        yield "second"
        return {"complete": True, "finishReason": "stop"}

    def complete_with_tools(self, messages, *, tools, max_tokens=1024):
        return {"choices": [{"message": {"content": "done", "tool_calls": []}}]}

    def shutdown(self):
        self.closed = True


def test_local_provider_contract_and_capability_layers():
    provider = LocalLlamaProvider(FakeEngine())
    assert provider.chat([{"role": "user", "content": "x"}]) == "ok"
    caps = provider.capabilities()
    assert caps["provider"]["streaming"] is True
    assert caps["provider"]["cancellation"] == "cooperative"
    assert caps["model"]["context_window"] == 4096
    assert caps["model"]["vision_input"] is False


def test_provider_cancel_isolated_repeatable_and_next_request_works():
    provider = LocalLlamaProvider(FakeEngine())
    first = provider.stream([], request_id="one", cancelled=lambda: False)
    assert next(first) == "first"
    assert provider.cancel("one") is True
    with pytest.raises(StopIteration) as end:
        next(first)
    assert end.value.value["finishReason"] == "cancelled"
    assert provider.cancel("one") is False

    second = provider.stream([], request_id="two", cancelled=lambda: False)
    assert list(second) == ["first", "second"]


class FakeProvider:
    id = "fake"
    loaded = False

    def chat(self, messages, **kwargs): return "fake"
    def stream(self, messages, **kwargs):
        yield "fake"
        return {"complete": True, "finishReason": "stop"}
    def complete(self, prompt, **kwargs): return "fake"
    def complete_with_tools(self, messages, **kwargs): return {"choices": []}
    def cancel(self, request_id): return False
    def health(self): return {"ok": True, "state": "ready"}
    def list_models(self): return [{"id": "fake-model"}]
    def capabilities(self): return {"provider": {"tool_calling": True}, "model": {"model_id": "fake-model"}}
    def shutdown(self): pass


def test_ai_service_selects_registered_provider_without_engine_dependency(tmp_path):
    config = tmp_path / "ai.json"
    config.write_text(json.dumps({"provider": "fake"}), encoding="utf-8")
    registry = ProviderRegistry()
    registry.register("fake", lambda values: FakeProvider())
    service = AIService(config, provider_registry=registry)
    assert service.chat([{"role": "user", "content": "x"}])["text"] == "fake"
    assert service.list_models() == [{"id": "fake-model"}]
    assert service.engine is None


def test_provider_initialization_failure_is_typed(tmp_path):
    config = tmp_path / "ai.json"
    config.write_text(json.dumps({"provider": "broken"}), encoding="utf-8")
    registry = ProviderRegistry()
    registry.register("broken", lambda values: (_ for _ in ()).throw(RuntimeError("secret path")))
    with pytest.raises(ProviderError) as failure:
        AIService(config, provider_registry=registry)
    assert failure.value.code == "provider_init_failed"
    assert "secret path" not in str(failure.value)


@pytest.mark.parametrize("payload, code", [
    ("{broken", "config_invalid_json"),
    (json.dumps({"n_ctx": 2}), "config_invalid_field"),
    (json.dumps({"schema_version": 99}), "config_version_unsupported"),
])
def test_invalid_config_falls_back_diagnosably_and_preserves_original(tmp_path, payload, code):
    path = tmp_path / "ai.json"
    path.write_text(payload, encoding="utf-8")
    service = AIService(path)
    assert service.config["n_ctx"] == 8192
    assert service.config_snapshot()["diagnostics"][0]["code"] == code
    assert path.read_text(encoding="utf-8") == payload


def test_missing_config_is_distinct_from_corruption(tmp_path):
    service = AIService(tmp_path / "missing.json")
    issue = service.config_snapshot()["diagnostics"][0]
    assert issue["code"] == "config_missing"
    assert issue["severity"] == "info"


def test_template_loader_keeps_valid_and_raw_invalid_entries(tmp_path):
    path = tmp_path / "ai_templates.json"
    invalid = {"id": "bad", "name": "bad", "prompt": ""}
    path.write_text(json.dumps([
        {"id": "good", "name": "Good", "prompt": "{{selection}}", "scope": "selection"},
        invalid,
    ]), encoding="utf-8")
    manager = PromptTemplateManager(path)
    assert manager.get("good").name == "Good"
    assert manager.load_issues[0]["code"] == "template_invalid"
    manager.save({"id": "new", "name": "New", "prompt": "{{document}}", "scope": "document"})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert invalid in saved


def test_broken_template_file_is_never_overwritten(tmp_path):
    path = tmp_path / "ai_templates.json"
    original = "[broken"
    path.write_text(original, encoding="utf-8")
    manager = PromptTemplateManager(path)
    with pytest.raises(ValueError, match="拒绝覆盖"):
        manager.save({"id": "new", "name": "New", "prompt": "text"})
    assert path.read_text(encoding="utf-8") == original


def test_queue_backpressure_preserves_terminal_events():
    bridge = RuntimeBridge.__new__(RuntimeBridge)
    bridge._pending = [{"name": "ai:stream", "payload": {"id": "old", "type": "done"}}]
    bridge._pending.extend(
        {"name": "ai:stream", "payload": {"id": "x", "type": "delta", "text": "x"}}
        for _ in range(1023)
    )
    bridge._append_pending({"name": "ai:stream", "payload": {
        "id": "new", "type": "error", "error": "safe",
    }})
    terminals = [item["payload"]["type"] for item in bridge._pending
                 if RuntimeBridge._is_ai_terminal(item)]
    assert terminals == ["done", "error"]
    assert len(bridge._pending) == 1024


def test_stream_error_is_typed_and_does_not_expose_internal_path():
    events = []
    finished = threading.Event()

    def emit(name, payload):
        events.append(payload)
        if payload.get("type") == "error":
            finished.set()

    bridge = RuntimeBridge.__new__(RuntimeBridge)
    bridge.host = type("Host", (), {"events": type("Events", (), {"emit": staticmethod(emit)})()})()
    bridge._ai_lock = threading.Lock()
    bridge._ai_cancel = {}

    def fail():
        raise FileNotFoundError("C:/private/models/secret.gguf")
        yield  # pragma: no cover

    bridge._start_ai_stream(fail)
    assert finished.wait(2)
    error = events[-1]
    assert error["errorCode"] == "model_not_found"
    assert error["errorType"] == "configuration"
    assert "secret.gguf" not in error["error"]


class AgentService:
    def __init__(self): self.calls = 0
    def complete_with_tools(self, messages, *, tools, cancelled, **kwargs):
        self.calls += 1
        return {"choices": [{"message": {"content": "no tools", "tool_calls": []}}]}


class NoTools:
    def contributions(self, kind): return {"notes.search": None}
    def contribution(self, kind, identifier):
        return type("Tool", (), {"side_effects": False, "permissions": (), "description": "read",
                                  "parameters": {}, "binding": "none"})()


def test_agent_model_requests_use_ai_service_surface():
    service = AgentService()
    runner = AgentRunner(service, NoTools(), lambda *args: None)
    with pytest.raises(ValueError, match="agent_tool_not_used"):
        asyncio.run(runner.run("question", retrieval_mode="notes"))
    assert service.calls == 1
    bridge_source = Path("runtime/bridge.py").read_text(encoding="utf-8")
    assert "AgentRunner(self.host.ai," in bridge_source
    assert "AgentRunner(self.host.ai.engine" not in bridge_source
